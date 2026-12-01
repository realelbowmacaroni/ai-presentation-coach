"""Pipeline orchestrator: Slot 0 -> analyzers (via slot Protocols) -> gating ->
store -> firewall projection.

``run_pipeline`` is slot-agnostic, so tests drive it with ``coach.testing.fakes``.
``run`` is the entry point called by the API (``coach.api.intake``): it builds the
real slots and calls ``run_pipeline``.

Rules honoured here: every detector starts at M2 (axes), Metrics-Only never calls
Slot G, one failing analyzer is recorded in the manifest and never aborts the run,
and raw media is deleted at the end unless the user opted to keep it.
"""

from __future__ import annotations

import contextlib
import logging
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coach.analyzers import fillers, gesture, pitch, speech_timing
from coach.compute import (
    ComputePlan,
    Hardware,
    RunMeter,
    ai_step,
    describe_device,
    detect_hardware,
    fallback_text,
    outcome_category,
)
from coach.compute import normalise as normalise_compute
from coach.compute import resolve as resolve_compute
from coach.compute.meter import attempt_seconds, take_pending_ai_steps
from coach.config import compute_hash, load_config
from coach.gating import axes
from coach.gating import manifest as mf
from coach.gating.firewall import project_for_ui
from coach.schemas import (
    AI_TAG,
    ChecklistItem,
    Event,
    Observation,
    SessionRecord,
    ShadowRating,
)
from coach.slots import (
    LandmarkTrack,
    LLMRequest,
    SlideDeck,
    Slot0Demuxer,
    SlotABTranscriber,
    SlotCProsody,
    SlotDPose,
    SlotE1Slides,
    SlotE2Sync,
    SlotGLLM,
    Transcript,
)
from coach.storage import retention
from coach.storage.store import EventStore

log = logging.getLogger(__name__)

ProgressFn = Callable[[str, float], None]
SETTING_TO_PRESET = {"class": "Class", "pitch": "Pitch", "lab": "Lab-Research", "other": "Other"}


@dataclass
class Slots:
    """Slot implementations. ``None`` means no adapter is available for that slot."""

    demuxer: Slot0Demuxer
    transcriber: SlotABTranscriber | None = None
    prosody: SlotCProsody | None = None
    pose: SlotDPose | None = None
    face: Any = None  # B3 head-orientation adapter (MediaPipe Face Landmarker)
    b2: dict[str, Any] | None = None  # Slot F provider settings for B2 (provider, model, key)
    d1b_vlm: Any = None  # optional D1b SlideLayoutVLM; never called in Metrics-Only
    slides: SlotE1Slides | None = None
    sync: SlotE2Sync | None = None
    llm: SlotGLLM | None = None
    llm_reason: str | None = None  # why ``llm`` is None: metrics_only | provider_off | no_key | provider_error
    llm_provider: str | None = None  # id of the provider chosen for Slot G (no key material)


@dataclass
class PipelineInputs:
    media_path: str
    pdf_path: str | None = None
    talk_type: str = "deck"
    setting: str = "class"
    keep_media: bool = False
    metrics_only: bool = False
    upload_dir: str | Path | None = None  # raw media inside this dir is auto-deleted
    delivery_override: str | None = None  # props | demo | mixed: speech only, no visual grading
    criteria: tuple[str, ...] = ()  # user-approved yes/no criteria; the only goal text Slot G sees


def _noop(stage: str, frac: float) -> None:
    return None


# ------------------------------------------------------------ small event builders


def _event(
    cfg: dict[str, Any],
    h: str,
    metric: str,
    n: int,
    t0: float,
    t1: float,
    value: dict[str, Any],
    tier: str,
    caveat: str,
    display: str,
) -> Event:
    return Event(
        id=f"{metric}-{n:04d}",
        metric=metric,
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier=tier,
        measurement_status="M2",
        display=display,
        caveat_key=caveat,
        pipeline_version=str(cfg["pipeline_version"]),
        config_hash=h,
    )


def filler_events(tr: Transcript, duration_s: float, cfg: dict[str, Any], h: str) -> list[Event]:
    """S3 from a verbatim transcript (Slot A+B). Caller guarantees ``tr.verbatim``."""
    ev = [
        _event(cfg, h, "S3", i, w.t0, w.t1, {"kind": "filler", "word": w.text}, "E4",
               "filler_experimental", "experimental")
        for i, w in enumerate(tr.filler_words)
    ]
    summary = {
        "kind": "summary",
        "count": len(tr.filler_words),
        "engine": tr.engine,
        "per_min": round(len(tr.filler_words) * 60.0 / duration_s, 1) if duration_s > 0 else None,
    }
    ev.append(
        _event(cfg, h, "S3", len(ev), 0.0, duration_s, summary, "E4",
               "filler_experimental", "experimental")
    )
    return ev


def slide_events(deck: SlideDeck, duration_s: float, cfg: dict[str, Any], h: str) -> list[Event]:
    """D1 (static Track A): words per slide, no timing."""
    return [
        _event(cfg, h, "D1", i, 0.0, duration_s, {"slide": s.index, "words": s.word_count},
               "E3", "slide_density", "measured")
        for i, s in enumerate(deck.slides)
    ]


def overlap_events(spans: Iterable[Any], cfg: dict[str, Any], h: str) -> list[Event]:
    """D2 (Track B): spoken-overlap share per slide span."""
    return [
        _event(cfg, h, "D2", i, sp.t_start, sp.t_end,
               {"slide": sp.index, "overlap_share": sp.reading_overlap},
               "E3", "slide_reading", "experimental")
        for i, sp in enumerate(s for s in spans if s.reading_overlap is not None)
    ]


# ------------------------------------------------------------------ orchestrator

_PLAIN_REASONS = {
    "ModelNotInstalledError": "a required model is not installed (run the model installer, then try again)",
}


# Slot G failure class (from ``classify_error``) -> manifest copy key in thresholds.yaml.
_LLM_REASON_KEYS = {
    "busy": mf.LLM_BUSY,
    "no_credit": mf.LLM_NO_CREDIT,
    "bad_key": mf.LLM_BAD_KEY,
}


def _plain_reason(exc: Exception) -> str:
    """One plain sentence fragment for the manifest; never a path or exception text."""
    return _PLAIN_REASONS.get(type(exc).__name__, "an unexpected error occurred while running it")



def run_pipeline(
    run_id: str,
    inputs: PipelineInputs,
    slots: Slots,
    config: dict[str, Any],
    *,
    store: EventStore | None = None,
    progress: ProgressFn = _noop,
    v1_records: Iterable[axes.V1Record] = (),
    plan: ComputePlan | None = None,
    hardware: Hardware | None = None,
) -> dict[str, Any]:
    """Run the whole pipeline and return the firewall-projected report dict.

    ``plan`` is the per-slot device plan (OPT-1). With no plan the run records its timings but
    does not sample hardware (RUN-H), so tests with fake slots start no background thread.
    """
    cfg_hash = compute_hash(config)
    version = str(config["pipeline_version"])
    compute_cfg = config.get("compute") or {}
    meter = RunMeter(
        sampling=plan.settings.sampling if plan is not None else False,
        interval_s=float(compute_cfg.get("sample_interval_s", 1.0)),
    )
    emit = progress
    notify = getattr(progress, "note", None)  # optional: a plain-words notice for the progress page

    def progress(stage: str, frac: float) -> None:
        if stage == "done":
            meter.end_stage()
        else:
            meter.stage(stage)
        emit(stage, frac)

    def report_slot(slot: str, adapter: Any) -> None:
        """Record the device a slot really used, and say so plainly if it fell back."""
        if plan is None:
            return
        planned = plan.slots.get(slot)
        if planned is None or planned.device is None:
            return
        hw = hardware or detect_hardware()
        rep_fn = getattr(adapter, "device_report", None)
        rep = rep_fn() if callable(rep_fn) else {}
        used = rep.get("device") or planned.device
        reason = rep.get("fallback") or (planned.fallback if planned.notice else None)
        threads = plan.cpu_threads or hw.cpu_threads
        meter.set_device(
            slot,
            {
                "requested": planned.requested,
                "device": used,
                "device_class": describe_device(used, hw, config, threads),
                "cpu_threads": threads if used == "cpu" else None,
                "fallback": reason,
            },
        )
        if reason:
            meter.add_fallback(slot, fallback_text(config, slot, reason, "fallback_summary"))
            if callable(notify):
                notify(fallback_text(config, slot, reason))

    exclusions: list[mf.Exclusion] = []
    events: list[Event] = []
    shadows: list[ShadowRating] = []
    observations: list[Observation] = []
    checklist: list[ChecklistItem] = []
    llm_run: dict[str, str] | None = None
    media = [p for p in (inputs.media_path, inputs.pdf_path) if p]

    def attempt(metric: str, fn: Callable[[], Any], provider: str | None = None) -> Any:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - one analyzer must never abort the run
            log.warning("analyzer %s failed: %s", metric, type(exc).__name__)
            reason = _plain_reason(exc)
            # A shared step (e.g. the transcript behind S1/S2/S3) lists each metric it feeds.
            for m in metric.split("/"):
                exclusions.append(mf.Exclusion(mf.ANALYZER_FAILED, m, reason, provider))
            return None

    def unavailable(metric: str) -> None:
        exclusions.append(mf.Exclusion(mf.ANALYZER_FAILED, metric, "no adapter available"))

    # Tier 2 plug-in toggles (config ``plugins``); a disabled plug-in is skipped and listed.
    plugin_cfg = config.get("plugins") or {}

    def plugin_on(metric: str) -> bool:
        if bool(plugin_cfg.get(metric, True)):
            return True
        exclusions.append(mf.Exclusion(mf.PLUGIN_DISABLED, metric))
        return False

    on = {m: plugin_on(m) for m in ("S5", "D1b", "D2", "D3", "B2", "B3")}

    try:
        # -------- Slot 0 (fatal: nothing can run without media)
        for step in take_pending_ai_steps():  # e.g. Suggest checklist, done before this run
            meter.add_ai_step(step)
        meter.start()
        progress("demux", 0.02)
        demux = slots.demuxer.demux(inputs.media_path)
        dur = float(demux.duration_s)

        # -------- Slot A+B transcript, then S1 / S2 / S3
        progress("transcribe", 0.1)
        transcript: Transcript | None = None
        if slots.transcriber is None:
            for m in ("S1", "S2", "S3"):
                unavailable(m)
        else:
            transcript = attempt("S1/S2/S3", lambda: slots.transcriber.transcribe(demux.audio))
            report_slot("asr", slots.transcriber)
        verbatim = False
        blocked: set[str] = set()
        if transcript is not None:
            progress("pace_pauses", 0.3)
            for metric, build in (
                ("S1", speech_timing.pace_events),
                ("S2", speech_timing.pause_events),
            ):
                events += attempt(metric, lambda b=build: b(transcript.words, dur, config, cfg_hash)) or []
            res = attempt("S3", lambda: fillers.detect_fillers(transcript, dur, config, cfg_hash))
            if res is not None:
                events += list(res.events)
                blocked.update(res.blocked_metrics)
                verbatim = "S3" not in res.blocked_metrics

        # -------- Slot C pitch
        progress("pitch", 0.45)
        if slots.prosody is None:
            unavailable("S4")
        else:
            events += (
                attempt(
                    "S4",
                    lambda: pitch.pitch_events(
                        slots.prosody.analyze(demux.audio), dur, config, cfg_hash
                    ),
                )
                or []
            )

        # -------- S5 loudness & audibility (same demuxed audio as Slot C)
        from coach.analyzers import loudness

        if on["S5"]:
            events += (
                attempt("S5", lambda: loudness.loudness_events(demux.audio, config, cfg_hash)) or []
            )

        # -------- Slot D framing gate + B1 (skipped when the delivery override is set)
        speech_only = inputs.delivery_override is not None
        framing_ok, skip_reason = True, None
        slide_spans: tuple[Any, ...] = ()
        has_video = bool(demux.frames)
        voice_only = inputs.talk_type == "voice_only"
        has_pdf = bool(inputs.pdf_path)
        if not speech_only:
            progress("gesture", 0.6)
            if has_video and slots.pose is None:
                unavailable("B1")
            elif has_video:
                track: LandmarkTrack | None = attempt("B1", lambda: slots.pose.track(demux.frames))
                if track is not None:
                    framing_ok, skip_reason = track.framing_ok, track.skip_reason
                    if framing_ok:
                        params = gesture.B1Params.from_config(config)
                        events += (
                            attempt("B1", lambda: gesture.build_events(track, params, version, cfg_hash))
                            or []
                        )

        # -------- Slot F (B2): illustrative-gesture band on flagged clips; never in Metrics-Only
        b1_events = [e for e in events if e.metric == "B1"]
        if (
            on["B2"]
            and has_video
            and not speech_only
            and framing_ok
            and b1_events
            and not inputs.metrics_only
        ):
            from coach.analyzers import illustrators

            b2_provider = (slots.b2 or {}).get("provider") or slots.llm_provider
            if slots.b2 and slots.b2.get("provider") in illustrators.PROVIDERS:
                from coach.slots import ClipRef

                def run_b2() -> list[Event]:
                    src = illustrators.VideoFrameSource(inputs.media_path)
                    words = transcript.words if transcript is not None else ()
                    try:
                        clf = illustrators.IllustratorClassifier(
                            slots.b2["provider"],
                            slots.b2["model"],
                            frame_source=lambda t, px: src(t, px),
                            passage_source=lambda a, b: illustrators.passage_for(
                                words, ClipRef(a, b)
                            ),
                            api_key=slots.b2.get("key"),
                            consent=True,  # intake requires consent before any upload is processed
                            params=illustrators.B2Params.from_config(config),
                        )
                        return illustrators.analyze(b1_events, clf, config, cfg_hash, dur)
                    finally:
                        src.close()

                events += attempt("B2", run_b2) or []
            elif (
                b2_provider
                and b2_provider != "none"
                and b2_provider not in illustrators.PROVIDERS
            ):
                from coach.settings.keys import provider_label

                fallback = (((config.get("copy") or {}).get("ai")) or {}).get(
                    "provider_fallback", ""
                )
                label = provider_label(config, str(b2_provider)) or str(fallback)
                exclusions.append(mf.Exclusion("b2_no_vision_adapter", "B2", None, label))

        # -------- Slot D head orientation (B3): facing the camera, not gaze; no identity
        if not on["B3"]:
            pass
        elif has_video and not speech_only and slots.face is not None:
            from coach.analyzers import facing

            samples = attempt("B3", lambda: slots.face.track(demux.frames))
            if samples is not None:
                events += attempt("B3", lambda: facing.analyze_samples(samples, config, cfg_hash)) or []
        elif has_video and not speech_only:
            unavailable("B3")

        if has_video and not speech_only and (slots.pose is not None or slots.face is not None):
            report_slot("pose", slots.pose or slots.face)

        # -------- Slots E1 / E2 slides (skipped when the delivery override is set)
        if not speech_only:
            progress("slides", 0.75)
        if not speech_only and not voice_only and has_pdf:
            # D1a clutter + D1c contrast: static Track A, PDF alone (no sync, no model, no network).
            from coach.analyzers import pdf_static

            static = attempt(
                "D1a/D1c", lambda: pdf_static.analyze_pdf_static(inputs.pdf_path, config, cfg_hash)
            )
            if static is not None:
                events += list(static.events)
                # A missing file is already the "no deck" line (D1); anything else is listed once.
                if static.exclusion is not None and static.exclusion.key != mf.NO_PDF_TRACK_A:
                    exclusions.append(static.exclusion)
            deck: SlideDeck | None = None
            if slots.slides is None:
                unavailable("D1")
            else:
                deck = attempt("D1", lambda: slots.slides.analyze(str(inputs.pdf_path)))
            if deck is not None:
                events += attempt("D1", lambda: slide_events(deck, dur, config, cfg_hash)) or []
                from coach.analyzers import assertion_evidence as ae

                d2_on, d3_on = on["D2"], on["D3"]
                if on["D1b"]:
                    vlm = None if inputs.metrics_only else slots.d1b_vlm  # Metrics-Only: no VLM call
                    ae_res = attempt(
                        "D1b",
                        lambda: ae.analyze_assertion_evidence(
                            inputs.pdf_path, config, cfg_hash, vlm=vlm
                        ),
                    )
                    if ae_res is not None:
                        events += list(ae_res.events)
                        if ae_res.exclusion is not None:
                            exclusions.append(ae_res.exclusion)
                if not (d2_on or d3_on):
                    pass  # both slide-sync plug-ins are off: no sync run
                elif slots.sync is None:
                    if d2_on:
                        exclusions.append(mf.Exclusion(mf.D2_AUTO_SYNC_UNAVAILABLE, "D2"))
                elif transcript is not None:
                    syncer = slots.sync
                    if hasattr(syncer, "for_run"):
                        syncer = syncer.for_run(dur)  # auto sync only (typed times were dropped)
                    sync = attempt("D2", lambda: syncer.sync(deck, transcript))
                    if sync is not None and sync.spans:
                        slide_spans = sync.spans  # D4 drift stays inside the syncer
                        if d2_on:
                            events += overlap_events(sync.spans, config, cfg_hash)
                        if d3_on:
                            from coach.analyzers import slide_dwell

                            starts = [float(s.t_start) for s in sync.spans]
                            events += (
                                attempt(
                                    "D3",
                                    lambda: slide_dwell.dwell_events(starts, dur, config, cfg_hash),
                                )
                                or []
                            )
                    elif getattr(getattr(syncer, "last_result", None), "exclusion_key", None):
                        exclusions.append(mf.Exclusion(syncer.last_result.exclusion_key, "D2"))

        # -------- gating (Axis 1 x Axis 2)
        progress("gating", 0.85)
        records = list(v1_records)
        slot_for_metric = {"S1": "asr", "S2": "asr", "S3": "asr", "B1": "pose", "B3": "pose"}
        gated: list[Event] = []
        for e in events:
            slot = slot_for_metric.get(e.metric)
            dev_cls = meter.device_class(slot) if plan is not None and slot is not None else None
            d = axes.classify(e, config, records, device_class=dev_cls)
            update: dict[str, Any] = {"measurement_status": d.status, "v1_passed": d.status == "M1"}
            if d.bucket == axes.EXPERIMENTAL:
                update["display"] = "experimental"
            if d.caveat_key and not e.caveat_key:
                update["caveat_key"] = d.caveat_key
            gated.append(e.model_copy(update=update))
        events = gated

        # -------- Slot G (never touched in Metrics-Only)
        metrics_only = inputs.metrics_only
        if metrics_only:
            pass
        elif slots.llm is None:
            label = _llm_label(slots, config)
            key = mf.LLM_NO_KEY if slots.llm_reason == "no_key" else mf.ANALYZER_FAILED
            reason = None if key == mf.LLM_NO_KEY else "no adapter available"
            exclusions.append(mf.Exclusion(key, "G", reason, label))
        elif transcript is not None:
            progress("llm", 0.9)
            from coach.analyzers.llm_byok import DEFAULTS as _llm_defaults
            from coach.analyzers.llm_byok import build_timed_transcript

            llm_cfg = {**_llm_defaults, **(config.get("llm") or {})}
            request = LLMRequest(
                transcript=build_timed_transcript(
                    transcript.words,
                    int(llm_cfg["transcript_line_words"]),
                    float(llm_cfg["transcript_pause_s"]),
                ),
                metrics=_metrics_for_llm(events),
                criteria=inputs.criteria,
                slide_timeline=tuple(slide_spans),
                duration_s=dur,
            )
            llm_label = _llm_label(slots, config)
            llm_started = time.monotonic()
            try:
                result = slots.llm.run(request)
                _record_ai_notes(meter, slots, llm_started, None)
            except Exception as exc:  # noqa: BLE001 - AI notes are optional; never abort the run
                from coach.analyzers.llm_byok import classify_error

                _record_ai_notes(meter, slots, llm_started, classify_error(exc))
                failure = exc
                specific = _LLM_REASON_KEYS.get(classify_error(exc))
                if specific is None:

                    def _reraise() -> None:
                        raise failure

                    attempt("G", _reraise, provider=llm_label)
                else:
                    log.warning("analyzer G failed: %s", classify_error(exc))
                    exclusions.append(mf.Exclusion(specific, "G", None, llm_label))
                result = None
            if result is not None:
                observations, shadows, checklist = _parse_llm(result.payload, inputs.criteria)
                llm_run = _llm_run_record(slots, result)

        # -------- store
        progress("store", 0.95)
        context = SETTING_TO_PRESET.get(inputs.setting.lower(), inputs.setting)
        record = SessionRecord(
            session_id=run_id,
            pipeline_version=version,
            config_hash=cfg_hash,
            talk_type=inputs.talk_type,
            context=context,
            events=events,
            shadow_ratings=shadows,
        )
        if store is not None:
            store.save_session(record)
        meter.end_stage()
        meter.stop()
        run_meta = meter.run_meta(pipeline_version=version, config_hash=cfg_hash)
        record = record.model_copy(update={"run_meta": run_meta})
        if store is not None:
            store.set_run_meta(run_id, run_meta)

        # -------- manifest + firewall
        blocked.update(e.metric for e in events if e.measurement_status == "M3")
        manifest = mf.build_manifest(
            config,
            has_video=has_video,
            has_pdf=has_pdf,
            voice_only=voice_only,
            speech_only=speech_only,
            framing_ok=framing_ok,
            framing_skip_reason=skip_reason,
            metrics_only=metrics_only,
            s3_available=verbatim,
            blocked_metrics=sorted(blocked),
            exclusions=exclusions,
        )
        payload = record.model_dump(mode="json")
        payload["observations"] = [o.model_dump(mode="json") for o in observations]
        payload["checklist"] = [c.model_dump(mode="json") for c in checklist]
        if observations or checklist:
            payload["ai_tag"] = AI_TAG
        if llm_run is not None:
            payload["llm"] = llm_run
        report = project_for_ui(payload, manifest=manifest)
        progress("done", 1.0)
        return report.model_dump(mode="json", exclude={"events": {"__all__": {"shadow_ratings"}}})
    finally:
        meter.stop()  # also when the run failed: no sampler thread outlives the run
        # Raw media is deleted after extraction, also when extraction failed.
        if not inputs.keep_media and inputs.upload_dir is not None:
            try:
                retention.purge_after_extraction(media, inputs.upload_dir)
            except Exception as exc:  # noqa: BLE001
                log.warning("raw media purge failed: %s", type(exc).__name__)


def _record_ai_notes(meter: RunMeter, slots: Slots, started: float, reason: str | None) -> None:
    """RUN-T: provider, model, attempts, seconds and outcome of the AI notes. Never the prompt."""
    try:
        llm = slots.llm
        meter.add_ai_step(
            ai_step(
                "ai_notes",
                slots.llm_provider or getattr(llm, "provider", None),
                getattr(llm, "model", None),
                attempt_seconds(llm, time.monotonic() - started),
                outcome_category(reason),
            )
        )
    except Exception:  # noqa: BLE001 - timing must never break the AI step
        return


def _metrics_for_llm(events: list[Event]) -> dict[str, Any]:
    """Gated metrics only: no M3, no shadow rows, summaries where one exists."""
    out: dict[str, list[dict[str, Any]]] = {}
    for e in events:
        if e.measurement_status == "M3" or e.display == "shadow":
            continue
        out.setdefault(e.metric, []).append(e.value)
    return {m: [v for v in vals if v.get("kind") == "summary"] or vals for m, vals in out.items()}


def _parse_llm(
    payload: dict[str, Any], criteria: Sequence[str] = ()
) -> tuple[list[Observation], list[ShadowRating], list[ChecklistItem]]:
    obs: list[Observation] = []
    for o in payload.get("observations") or []:
        with contextlib.suppress(ValueError):
            obs.append(Observation.model_validate(o))
    shadow: list[ShadowRating] = []
    for s in payload.get("shadow_ratings") or []:
        with contextlib.suppress(ValueError):
            shadow.append(ShadowRating.model_validate(s))
    approved = set(criteria)  # only criteria the user approved; anything else is dropped
    checklist: list[ChecklistItem] = []
    for c in payload.get("checklist") or []:
        with contextlib.suppress(ValueError):
            item = ChecklistItem.model_validate(c)
            if item.criterion in approved:
                checklist.append(item)
    return obs, shadow, checklist


# ------------------------------------------------------------- API entry point


class _FaceFrames:
    """Binds the face landmarker to the demuxer's sampled frames (same frames as B1)."""

    def __init__(self, landmarker: Any, frame_path: Callable[[Any], Any]) -> None:
        self.landmarker, self.frame_path = landmarker, frame_path

    def track(self, frames: tuple[Any, ...]) -> Any:
        from coach.analyzers.pose_frames import load_rgb, subsample

        picked = subsample(frames, self.landmarker.params.sample_fps)
        return self.landmarker.track(picked, load_image=lambda f: load_rgb(self.frame_path(f)))


def _llm_run_record(slots: Slots, result: Any) -> dict[str, str] | None:
    """{provider, model, prompt_version} of the Slot G run, or None if any is unknown.
    Built from the selected provider id and the adapter's pinned values, never key material."""
    pid = slots.llm_provider or getattr(slots.llm, "provider", None)
    pid = pid or (getattr(result, "params", None) or {}).get("provider")
    record = {
        "provider": str(pid or "").strip(),
        "model": str(getattr(result, "model", "") or "").strip(),
        "prompt_version": str(getattr(result, "prompt_version", "") or "").strip(),
    }
    return record if all(record.values()) else None


def _llm_label(slots: Slots, config: dict[str, Any]) -> str:
    """Provider label for manifest lines. Never contains key material."""
    from coach.settings.keys import provider_label

    pid = slots.llm_provider or getattr(slots.llm, "provider", None)
    fallback = (((config.get("copy") or {}).get("ai")) or {}).get("provider_fallback", "")
    return provider_label(config, pid) or str(fallback)


def selected_provider(config: dict[str, Any], store: Any = None) -> str:
    """Provider for Slot G: the Settings choice if there is one, else ``llm.provider``."""
    chosen = None
    with contextlib.suppress(Exception):
        from coach.settings.keys import KeyStore

        chosen = (store if store is not None else KeyStore()).selected_provider()
    if chosen:
        return str(chosen)
    configured = str((config.get("llm") or {}).get("provider", "none"))
    return {"anthropic_api": "anthropic"}.get(configured, configured)


def resolve_llm(
    config: dict[str, Any],
    metrics_only: bool,
    *,
    store: Any = None,
    transport: Any = None,
) -> tuple[SlotGLLM | None, str | None]:
    """Slot G adapter plus a reason code when there is none.

    Reasons: ``metrics_only``, ``provider_off`` (provider none), ``no_key`` (no key saved
    for the selected provider) and ``provider_error`` (the adapter could not be built).
    Only the selected provider's key and default model are used: never a fallback to
    another provider or to a local command-line tool.
    """
    if metrics_only:
        return None, "metrics_only"
    try:
        from coach.analyzers.llm_byok import ByokLLM
        from coach.settings.keys import LLM_PROVIDERS, KeyStore

        store = store if store is not None else KeyStore()
        section = config.get("llm") or {}
        provider = selected_provider(config, store)
        if provider == "none":
            return None, "provider_off"
        if provider not in LLM_PROVIDERS:
            return None, "provider_error"
        key = store.get_secret(provider)
        if not key:
            return None, "no_key"
        entry = (section.get("providers") or {}).get(provider) or {}
        params = {k: section[k] for k in (
            "timeout_s",
            "max_tokens",
            "temperature",
            "quote_time_tolerance_s",
            "quote_min_words",
        ) if k in section}
        extra: dict[str, Any] = {"transport": transport} if transport is not None else {}
        extra["retry"] = section.get("retry")
        llm = ByokLLM(
            provider,
            str(entry.get("model") or section.get("model") or ""),
            key,
            prompt_version=str(section.get("prompt_version", "")),
            criteria_prompt_version=str(
                (config.get("criteria") or {}).get("draft_prompt_version", "")
            ),
            params=params,
            **extra,
        )
        return llm, None
    except Exception:  # noqa: BLE001 - never surface provider or key details
        return None, "provider_error"


def build_llm(config: dict[str, Any], metrics_only: bool, store: Any = None) -> SlotGLLM | None:
    """Slot G adapter or ``None`` (see ``resolve_llm`` for the reason)."""
    return resolve_llm(config, metrics_only, store=store)[0]


def default_slots(
    config: dict[str, Any],
    metrics_only: bool,
    key_store: Any | None = None,
) -> Slots:
    """Real slot adapters. A missing or unbuildable adapter is left ``None`` and
    shows up in the manifest."""
    from coach.analyzers.slot0_media import FFmpegDemuxer

    media = config.get("media") or {}
    demuxer = FFmpegDemuxer(
        require_video=False,
        sample_fps=media.get("frame_sample_fps"),
        max_height=media.get("frame_max_height"),
    )
    slots = Slots(demuxer=demuxer)
    with contextlib.suppress(Exception):
        from coach.analyzers.asr_local import LocalVerbatimASR

        slots.transcriber = LocalVerbatimASR(config)
    with contextlib.suppress(Exception):
        slots.prosody = pitch.ParselmouthProsody(config)
    with contextlib.suppress(Exception):
        from coach.analyzers.pose_frames import FramePose

        landmarker = gesture.MediaPipeLandmarker(cfg=config)
        slots.pose = FramePose(landmarker, demuxer.frame_path, config)
    with contextlib.suppress(Exception):
        from coach.analyzers.facing import MediaPipeFaceLandmarker

        face = MediaPipeFaceLandmarker(cfg=config)
        slots.face = _FaceFrames(face, demuxer.frame_path)
    with contextlib.suppress(Exception):
        from coach.analyzers.slides_pdf import PdfSlides

        slots.slides = PdfSlides()
        with contextlib.suppress(Exception):
            from coach.analyzers.slide_sync import AutoTimeSync

            slots.sync = AutoTimeSync(config)  # automatic estimate; typed times were dropped
    slots.llm, slots.llm_reason = resolve_llm(config, metrics_only, store=key_store)
    slots.llm_provider = selected_provider(config, key_store)
    if slots.llm is not None:  # resolve_llm is None in Metrics-Only: B2 never gets a slot there
        with contextlib.suppress(Exception):
            from coach.analyzers import illustrators as _il
            from coach.settings.keys import LLM_PROVIDERS, KeyStore

            provider = str(slots.llm_provider)
            if provider in _il.PROVIDERS and provider in LLM_PROVIDERS:
                key = (key_store if key_store is not None else KeyStore()).get_secret(provider)
                if key:
                    section = config.get("llm") or {}
                    entry = (section.get("providers") or {}).get(provider) or {}
                    slots.b2 = {
                        "provider": provider,
                        "model": str(
                            (config.get("B2") or {}).get("model")
                            or entry.get("model")
                            or section.get("model")
                            or ""
                        ),
                        "key": key,
                    }
    return slots


def apply_plan(slots: Slots, plan: ComputePlan) -> None:
    """Hand each slot its device from the compute plan. The slot adapter does the device work
    (D6); a slot with no ``configure_compute`` simply runs as it always did."""
    configure = getattr(slots.transcriber, "configure_compute", None)
    if callable(configure):
        configure(plan.device("asr"), plan.cpu_threads, plan.vram_headroom_mb)


def run(request: Any, progress: ProgressFn = _noop) -> dict[str, Any]:
    """API entry point: ``run(JobRequest, progress) -> dict`` (see ``coach.api.intake``)."""
    config, _ = load_config()
    inputs = PipelineInputs(
        media_path=str(request.video_path),
        pdf_path=str(request.pdf_path) if request.pdf_path else None,
        talk_type=request.talk_type,
        setting=request.setting,
        keep_media=request.keep_media,
        metrics_only=request.metrics_only,
        upload_dir=Path(request.video_path).parent,
        delivery_override=getattr(request, "delivery_override", None),
        criteria=tuple(getattr(request, "approved_criteria", ()) or ()),
    )
    hw = detect_hardware()
    saved = None
    with contextlib.suppress(Exception):
        from coach.settings.keys import KeyStore

        saved = KeyStore().compute_settings()
    plan = resolve_compute(normalise_compute(saved, config, hw), hw, config)
    slots = default_slots(config, request.metrics_only)
    apply_plan(slots, plan)
    return run_pipeline(
        request.session_id, inputs, slots, config, progress=progress, plan=plan, hardware=hw
    )
