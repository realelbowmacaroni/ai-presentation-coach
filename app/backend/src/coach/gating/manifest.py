"""Context-aware "What We Did Not Assess" manifest.

Lists every metric family that was not assessed in this run, each with a
plain-English reason. The reason copy lives in the config under
``copy.not_assessed`` (key -> text); this module only decides which keys apply.
A copy template may use ``{metric}``, ``{reason}`` and ``{provider}`` placeholders.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

# Never assessed, in every run.
ALWAYS_EXCLUDED = (
    "overall_grade",
    "emotion_inference",
    "identity_inference",
    "persuasion_word_choice",
)

NO_VIDEO = "no_video"
FRAMING_SKIP_B1 = "framing_skip_b1"
NO_PDF_TRACK_A = "no_pdf_track_a"
NO_PDF_TRACK_B = "no_pdf_track_b"
VOICE_ONLY_SLIDES = "voice_only_slides"
SPEECH_ONLY_OVERRIDE = "speech_only_override"
D2_AUTO_SYNC_UNAVAILABLE = "d2_auto_sync_unavailable"
METRICS_ONLY_LLM_OFF = "metrics_only_llm_off"
LLM_NO_KEY = "llm_no_key"
S3_UNAVAILABLE = "s3_unavailable"
S3_DISCOURSE_MARKERS = "s3_discourse_markers"
BLOCKED_DETECTOR = "blocked_detector"
ANALYZER_FAILED = "analyzer_failed"
PLUGIN_DISABLED = "plugin_disabled"
LLM_BUSY = "llm_busy"
LLM_NO_CREDIT = "llm_no_credit"
LLM_BAD_KEY = "llm_bad_key"


@dataclass(frozen=True)
class Exclusion:
    """An exclusion reported by an analyzer or the pipeline (e.g. a framing-gate
    skip of B1, a voice-only skip of slide metrics, a failed analyzer)."""

    key: str
    metric: str | None = None
    reason: str | None = None
    provider: str | None = None  # label of the AI provider, for ``{provider}`` in the copy


@dataclass(frozen=True)
class ManifestEntry:
    key: str
    text: str
    metric: str | None = None


def _decode_reason(legend: Mapping[str, Any], reason: str | None) -> str:
    """Plain sentence for an internal reason code.

    Free text (it contains a space) passes through unchanged. An empty or unknown code falls
    back to the configured generic sentence, or to the code itself when none is configured.
    """
    reasons = legend.get("reasons") or {}
    if reason and reason in reasons:
        return str(reasons[reason])
    if reason and " " in reason.strip():
        return reason
    return str(reasons.get("generic") or reason or "")


def _metric_name(legend: Mapping[str, Any], metric: str | None) -> str:
    """Plain name for a metric ID (or composite ID like 'D1a and D1c'), never a bare ID."""
    if not metric:
        return ""
    names = legend.get("metric_names") or {}
    if metric in names:
        return str(names[metric])
    for sep in (" and ", "/"):
        if sep in metric:
            parts = [p.strip() for p in metric.split(sep)]
            if all(p in names for p in parts):
                return " and ".join(str(names[p]) for p in parts)
    return str(legend.get("unnamed_measure") or metric)


def render_exclusion(copy: Mapping[str, Any], ex: Exclusion, legend: Mapping[str, Any] | None = None) -> str:
    legend = legend or {}
    # A metric-specific override (e.g. ``analyzer_failed_G``) wins over the generic copy.
    template = copy.get(f"{ex.key}_{ex.metric}") if ex.metric else None
    template = template or copy.get(ex.key)
    if not template:
        # No copy configured for this key: a generic plain sentence, never the raw key.
        return str(legend.get("not_assessed_generic") or "Something was not assessed in this run.")
    return str(template).format(
        metric=ex.metric or "",
        metric_name=_metric_name(legend, ex.metric),
        reason=_decode_reason(legend, ex.reason),
        provider=ex.provider or "",
    ).strip()


def manifest_entries(
    config: Mapping[str, Any],
    *,
    has_video: bool = True,
    has_pdf: bool = True,
    voice_only: bool = False,
    speech_only: bool = False,
    framing_ok: bool = True,
    framing_skip_reason: str | None = None,
    metrics_only: bool = False,
    s3_available: bool = True,
    blocked_metrics: Iterable[str] = (),
    exclusions: Iterable[Exclusion | str | tuple[str, str]] = (),
) -> list[ManifestEntry]:
    copy = ((config.get("copy") or {}).get("not_assessed")) or {}
    legend = config.get("legend") or {}
    items: list[Exclusion] = [Exclusion(k) for k in ALWAYS_EXCLUDED]

    if speech_only:
        # Props / Demo / Mixed override: speech only, no visual grading.
        items.append(Exclusion(SPEECH_ONLY_OVERRIDE))
    else:
        if not has_video:
            items.append(Exclusion(NO_VIDEO, "B1"))
        elif not framing_ok:
            items.append(Exclusion(FRAMING_SKIP_B1, "B1", framing_skip_reason))
        if voice_only:
            items.append(Exclusion(VOICE_ONLY_SLIDES, "D1"))
        elif not has_pdf:
            items.append(Exclusion(NO_PDF_TRACK_A, "D1"))
            items.append(Exclusion(NO_PDF_TRACK_B, "D2"))
    if metrics_only:
        items.append(Exclusion(METRICS_ONLY_LLM_OFF, "G"))
    if not s3_available:
        items.append(Exclusion(S3_UNAVAILABLE, "S3"))
    blocked = tuple(blocked_metrics)
    items.extend(Exclusion(BLOCKED_DETECTOR, m) for m in blocked if m != "S3" or s3_available)
    normalised: list[Exclusion] = []
    for ex in exclusions:
        if isinstance(ex, str):
            ex = Exclusion(ex)
        elif isinstance(ex, tuple):
            ex = Exclusion(*ex)
        normalised.append(ex)
    # S3 ran and produced a count (available, not blocked, not failed): say what
    # the count does not cover.
    s3_failed = any(e.key == ANALYZER_FAILED and e.metric == "S3" for e in normalised)
    if s3_available and "S3" not in blocked and not s3_failed:
        items.append(Exclusion(S3_DISCOURSE_MARKERS, "S3"))
    items.extend(normalised)

    seen: set[tuple[str, str | None]] = set()
    out: list[ManifestEntry] = []
    for ex in items:
        ident = (ex.key, ex.metric)
        if ident in seen:
            continue
        seen.add(ident)
        out.append(ManifestEntry(ex.key, render_exclusion(copy, ex, legend), ex.metric))
    return out


def build_manifest(config: Mapping[str, Any], **context: Any) -> list[str]:
    """Return the plain-English "What We Did Not Assess" lines. Never empty."""
    return [e.text for e in manifest_entries(config, **context)]
