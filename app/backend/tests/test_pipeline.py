import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from coach import pipeline
from coach.api.intake import JobRequest
from coach.config import compute_hash, load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.schemas import ReportPayload
from coach.settings.keys import KeyStore
from coach.slots import LandmarkTrack
from coach.storage.store import EventStore
from coach.testing import fakes

CFG, _ = load_config()
# D2/D3 default off until gate TODO-16 clears (#282); these tests check the sync path itself.
SYNC_ON = {**CFG, "plugins": {**CFG["plugins"], "D2": True, "D3": True}}


def full_slots(**over):
    base = Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=fakes.FakePose(),
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=fakes.FakeLLM(),
    )
    return replace(base, **over)


@pytest.fixture
def upload(tmp_path):
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    (d / "deck.pdf").write_bytes(b"y")
    return d


def inputs(upload, **kw):
    return PipelineInputs(
        media_path=str(upload / "video.mp4"),
        pdf_path=str(upload / "deck.pdf"),
        upload_dir=upload.parent,
        **kw,
    )


class SpyLLM:
    def __init__(self):
        self.calls = 0

    def run(self, request):
        self.calls += 1
        return fakes.FakeLLM().run(request)


def test_pipeline_end_to_end_with_fakes(upload, tmp_path):
    with EventStore(tmp_path / "t.db") as store:
        out = run_pipeline("r1", inputs(upload), full_slots(), SYNC_ON, store=store)
        stored = store.get_run("r1")
    metrics = {e["metric"] for e in out["events"]}
    assert {"S1", "S2", "S3", "S4", "B1", "D1", "D2"} <= metrics
    assert stored.pipeline_version == CFG["pipeline_version"]
    assert stored.config_hash == compute_hash(SYNC_ON)
    assert len(stored.events) == len(out["events"]) > 0
    assert all(e.pipeline_version == stored.pipeline_version for e in stored.events)
    assert all(e.measurement_status == "M2" for e in stored.events)
    assert out["overall_score"] is None and out["what_we_did_not_assess"]
    ReportPayload.model_validate(out)
    # raw media removed after extraction
    assert not (upload / "video.mp4").exists() and not (upload / "deck.pdf").exists()


def test_keep_media_leaves_files(upload):
    run_pipeline("r1", inputs(upload, keep_media=True), full_slots(), CFG)
    assert (upload / "video.mp4").exists()


def test_metrics_only_never_calls_slot_g(upload):
    spy = SpyLLM()
    out = run_pipeline("r1", inputs(upload, metrics_only=True), full_slots(llm=spy), CFG)
    assert spy.calls == 0
    assert out["observations"] == [] and out["ai_tag"] is None
    assert any("Metrics-Only" in line for line in out["what_we_did_not_assess"])
    run_pipeline("r1", inputs(upload), full_slots(llm=spy), CFG)
    assert spy.calls == 1


def test_failed_analyzer_listed_not_fatal(upload):
    class Boom:
        def analyze(self, audio):
            raise RuntimeError("boom")

    out = run_pipeline("r1", inputs(upload), full_slots(prosody=Boom()), CFG)
    metrics = {e["metric"] for e in out["events"]}
    assert "S4" not in metrics and {"S1", "S2", "B1"} <= metrics
    nas = out["what_we_did_not_assess"]
    assert any("S4" in line and "could not be computed" in line for line in nas)
    assert not any("RuntimeError" in line for line in nas)  # no raw exception names for users
    assert not (upload / "video.mp4").exists()


def test_missing_model_lists_each_metric_with_plain_reason(upload):
    class ModelNotInstalledError(Exception):
        pass

    class NoModel:
        def transcribe(self, audio):
            raise ModelNotInstalledError("C:/secret/path/model.bin")

    out = run_pipeline("r1", inputs(upload), full_slots(transcriber=NoModel()), CFG)
    metrics = {e["metric"] for e in out["events"]}
    assert not metrics & {"S1", "S2", "S3"}
    nas = out["what_we_did_not_assess"]
    for label in ("Speaking pace (S1)", "Pauses (S2)"):
        line = next(n for n in nas if n.startswith(label))
        assert "model is not installed" in line
    assert any(n.startswith("Filler words (S3)") for n in nas)  # has its own wording
    text = " ".join(nas)
    assert "secret" not in text and "ModelNotInstalledError" not in text and "S1/S2/S3" not in text


def test_slot0_failure_still_deletes_media(upload):
    class BadDemux:
        def demux(self, path):
            raise RuntimeError("no audio")

    with pytest.raises(RuntimeError):
        run_pipeline("r1", inputs(upload), full_slots(demuxer=BadDemux()), CFG)
    assert not (upload / "video.mp4").exists()


def test_framing_gate_skip_lists_b1(upload):
    class PiP:
        def track(self, frames):
            return LandmarkTrack(samples=(), framing_ok=False, skip_reason="pip")

    out = run_pipeline("r1", inputs(upload), full_slots(pose=PiP()), CFG)
    assert "B1" not in {e["metric"] for e in out["events"]}
    assert any("hands were not reliably" in line for line in out["what_we_did_not_assess"])


def test_stock_whisper_never_yields_s3(upload):
    class Stock:
        def transcribe(self, audio):
            t = fakes.FakeTranscriber().transcribe(audio)
            return replace(t, verbatim=False, filler_words=())

    out = run_pipeline("r1", inputs(upload), full_slots(transcriber=Stock()), CFG)
    assert "S3" not in {e["metric"] for e in out["events"]}
    assert any("verbatim speech engine" in line for line in out["what_we_did_not_assess"])


def test_voice_only_skips_slide_metrics(upload):
    out = run_pipeline("r1", inputs(upload, talk_type="voice_only"), full_slots(), CFG)
    assert not {"D1", "D2"} & {e["metric"] for e in out["events"]}
    assert any("talk without slides" in line for line in out["what_we_did_not_assess"])


def test_run_matches_api_runner_signature(upload, monkeypatch):
    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: full_slots())
    req = JobRequest(
        session_id="r1",
        video_path=Path(upload / "video.mp4"),
        pdf_path=Path(upload / "deck.pdf"),
        talk_type="deck",
        setting="class",
        keep_media=False,
        metrics_only=True,
    )
    stages = []
    out = pipeline.run(req, lambda stage, frac: stages.append(stage))
    assert out["session_id"] == "r1" and out["context"] == "Class"
    assert stages[0] == "demux" and stages[-1] == "done"


def test_run_passes_delivery_override_through(upload, monkeypatch):
    seen = {}

    def spy(run_id, inp, slots, config, **kw):
        seen["override"] = inp.delivery_override
        return {}

    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: full_slots())
    monkeypatch.setattr(pipeline, "run_pipeline", spy)
    for override in ("mixed", None):
        req = JobRequest(
            session_id="r1",
            video_path=Path(upload / "video.mp4"),
            pdf_path=Path(upload / "deck.pdf"),
            talk_type="deck",
            setting="class",
            keep_media=False,
            metrics_only=True,
            delivery_override=override,
        )
        pipeline.run(req)
        assert seen["override"] == override


class SpyPose(fakes.FakePose):
    def __init__(self):
        self.calls = 0

    def track(self, frames):
        self.calls += 1
        return super().track(frames)


class SpySlides(fakes.FakeSlides):
    def __init__(self):
        self.calls = 0

    def analyze(self, pdf_path):
        self.calls += 1
        return super().analyze(pdf_path)


def test_delivery_override_is_speech_only(upload):
    pose, slides = SpyPose(), SpySlides()
    out = run_pipeline(
        "r1",
        inputs(upload, delivery_override="props"),
        full_slots(pose=pose, slides=slides),
        CFG,
    )
    metrics = {e["metric"] for e in out["events"]}
    assert not {"B1", "D1", "D2"} & metrics
    assert {"S1", "S2"} <= metrics
    assert pose.calls == 0 and slides.calls == 0
    copy = CFG["copy"]["not_assessed"]
    lines = out["what_we_did_not_assess"]
    assert copy["speech_only_override"] in lines
    assert not any("Gesture and hand movement" in line for line in lines)
    assert not any("Words per slide" in line or "Slide-reading overlap" in line for line in lines)
    assert not any("no adapter available" in line for line in lines)


def test_deck_without_sync_slot_lists_d2_auto_sync_unavailable(upload):
    out = run_pipeline("r1", inputs(upload), full_slots(sync=None), SYNC_ON)
    metrics = {e["metric"] for e in out["events"]}
    assert "D1" in metrics and "D2" not in metrics
    lines = out["what_we_did_not_assess"]
    expected = CFG["copy"]["not_assessed"]["d2_auto_sync_unavailable"].format(metric="D2")
    assert expected in lines
    assert not any("type" in line.lower() and "time" in line.lower() for line in lines)
    assert not any("enter" in line.lower() and "time" in line.lower() for line in lines)


def test_deck_with_sync_slot_yields_d2(upload):
    out = run_pipeline("r1", inputs(upload), full_slots(), SYNC_ON)
    assert "D2" in {e["metric"] for e in out["events"]}


class RecordingLLM(fakes.FakeLLM):
    def __init__(self):
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        return super().run(request)


def _job(upload, **kw):
    return SimpleNamespace(
        session_id="r1",
        video_path=Path(upload / "video.mp4"),
        pdf_path=Path(upload / "deck.pdf"),
        talk_type="deck",
        setting="class",
        keep_media=False,
        **{"metrics_only": False, **kw},
    )


def test_run_forwards_approved_criteria_only_to_slot_g(upload, monkeypatch):
    llm = RecordingLLM()
    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: full_slots(llm=llm))
    seen = {}
    real = pipeline.run_pipeline

    def spy(run_id, inp, slots, config, **kw):
        seen["criteria"] = inp.criteria
        return real(run_id, inp, slots, config, store=EventStore(upload.parent / "t.db"), **kw)

    monkeypatch.setattr(pipeline, "run_pipeline", spy)
    pipeline.run(_job(upload, approved_criteria=("Opens with a question",)))
    assert seen["criteria"] == ("Opens with a question",)
    assert [r.criteria for r in llm.requests] == [("Opens with a question",)]


def test_goal_without_approved_criteria_sends_no_criteria(upload, tmp_path):
    llm = RecordingLLM()
    inp = inputs(upload)
    assert inp.criteria == ()
    with EventStore(tmp_path / "t.db") as store:
        run_pipeline("r1", inp, full_slots(llm=llm), CFG, store=store)
    assert len(llm.requests) == 1 and llm.requests[0].criteria == ()


def test_run_defaults_criteria_to_empty_when_request_lacks_field(upload, monkeypatch):
    seen = {}

    def spy(run_id, inp, slots, config, **kw):
        seen["criteria"] = inp.criteria
        return {}

    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: full_slots())
    monkeypatch.setattr(pipeline, "run_pipeline", spy)
    pipeline.run(_job(upload, metrics_only=True))
    assert seen["criteria"] == ()


def test_metrics_only_never_calls_slot_g_even_with_criteria(upload, tmp_path):
    llm = RecordingLLM()
    with EventStore(tmp_path / "t.db") as store:
        run_pipeline(
            "r1",
            inputs(upload, metrics_only=True, criteria=("Opens with a question",)),
            full_slots(llm=llm),
            CFG,
            store=store,
        )
    assert llm.requests == []


def test_build_llm_none_in_metrics_only_and_provider_none(tmp_path):
    store = KeyStore(tmp_path, use_keyring=False)
    store.set_key("gemini", "sk-test-key")
    assert pipeline.build_llm({"llm": {"provider": "gemini"}}, True, store=store) is None
    assert pipeline.build_llm({"llm": {"provider": "none"}}, False, store=store) is None
    assert pipeline.build_llm({"llm": {"provider": "none"}}, True, store=store) is None


def test_build_llm_builds_adapter_with_criteria_version(tmp_path):
    store = KeyStore(tmp_path, use_keyring=False)
    store.set_key("gemini", "sk-test-key")
    llm = pipeline.build_llm(
        {"llm": {"provider": "gemini", "model": "m"}, "criteria": {"draft_prompt_version": "crit-7"}},
        False,
        store=store,
    )
    assert llm is not None and llm.criteria_prompt_version == "crit-7"


@pytest.mark.parametrize("bad", ["claude_cli", "codex_cli"])
def test_build_llm_rejects_cli_providers(tmp_path, bad):
    store = KeyStore(tmp_path, use_keyring=False)
    assert pipeline.build_llm({"llm": {"provider": bad, "model": "m"}}, False, store=store) is None


class ChecklistLLM:
    """Fake Slot G returning two approved items and one the user never approved."""

    def run(self, request):
        def item(criterion, met):
            return {"criterion": criterion, "met": met, "claim_timestamps": [1.0]}

        payload = {
            "ai_tag": "AI-written, unvalidated",
            "observations": [],
            "shadow_ratings": [],
            "checklist": [
                item("Opens with a question", True),
                item("States the ask", False),
                item("Unapproved extra", True),
            ],
        }
        base = fakes.FakeLLM().run(request)
        return replace(base, payload=payload)


def test_checklist_reaches_payload_with_ai_tag_and_no_score(upload, tmp_path):
    crit = ("Opens with a question", "States the ask")
    with EventStore(tmp_path / "t.db") as store:
        out = run_pipeline(
            "r1", inputs(upload, criteria=crit), full_slots(llm=ChecklistLLM()), CFG, store=store
        )
    assert [c["criterion"] for c in out["checklist"]] == list(crit)
    assert out["ai_tag"] == "AI-written, unvalidated"
    assert out["overall_score"] is None
    ReportPayload.model_validate(out)
    assert not {"met_count", "score", "total", "percent"} & set(out)


def test_checklist_empty_in_metrics_only(upload, tmp_path):
    with EventStore(tmp_path / "t.db") as store:
        out = run_pipeline(
            "r1",
            inputs(upload, metrics_only=True, criteria=("Opens with a question",)),
            full_slots(llm=ChecklistLLM()),
            CFG,
            store=store,
        )
    assert out["checklist"] == [] and out["ai_tag"] is None
    assert any("Metrics-Only" in line for line in out["what_we_did_not_assess"])


def test_parse_llm_drops_unapproved_and_invalid_items():
    raw = {"checklist": [{"criterion": "A", "met": True}, {"criterion": "B", "met": True}, {"x": 1}]}
    assert [i.criterion for i in pipeline._parse_llm(raw, ("A",))[2]] == ["A"]
    assert pipeline._parse_llm(raw)[2] == []

def test_slot_g_request_transcript_has_time_prefixed_lines(upload, tmp_path):
    llm = RecordingLLM()
    run_pipeline("r1", inputs(upload), full_slots(llm=llm), CFG, store=EventStore(tmp_path / "t.db"))
    lines = llm.requests[0].transcript.splitlines()
    assert lines and all(re.match(r"^\[\d+\.\d\] \S", ln) for ln in lines)
    starts = [float(ln[1 : ln.index("]")]) for ln in lines]
    assert starts == sorted(starts)


def test_llm_run_record_uses_provider_id_and_never_empty(upload):
    out = run_pipeline("r1", inputs(upload), full_slots(llm_provider="gemini"), CFG)
    assert out["llm"] == {"provider": "gemini", "model": "fake-llm", "prompt_version": "fake-0"}
    out = run_pipeline("r1", inputs(upload), full_slots(), CFG)
    assert out["llm"] is None  # unknown provider id: no record, never ""
    out = run_pipeline("r1", inputs(upload, metrics_only=True), full_slots(llm=None), CFG)
    assert out["llm"] is None


def test_metrics_only_carries_approved_list_unevaluated(upload):
    spy = SpyLLM()
    crit = ("Opens with a question", "Ends with a call to action")
    out = run_pipeline(
        "r1", inputs(upload, metrics_only=True, criteria=crit), full_slots(llm=spy), CFG
    )
    assert spy.calls == 0
    assert out["checklist"] == []
    assert out["unevaluated_checklist"] == list(crit)
    assert any("checklist was not evaluated" in s for s in out["what_we_did_not_assess"])
    assert out["overall_score"] is None
    plain = run_pipeline("r1", inputs(upload, metrics_only=True), full_slots(llm=spy), CFG)
    assert plain["unevaluated_checklist"] == []
    assert not any("checklist was not evaluated" in s for s in plain["what_we_did_not_assess"])
