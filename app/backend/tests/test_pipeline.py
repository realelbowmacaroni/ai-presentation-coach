from dataclasses import replace
from pathlib import Path

import pytest

from coach import pipeline
from coach.api.intake import JobRequest
from coach.config import compute_hash, load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.schemas import ReportPayload
from coach.slots import LandmarkTrack
from coach.storage.store import EventStore
from coach.testing import fakes

CFG, _ = load_config()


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
        out = run_pipeline("r1", inputs(upload), full_slots(), CFG, store=store)
        stored = store.get_run("r1")
    metrics = {e["metric"] for e in out["events"]}
    assert {"S1", "S2", "S3", "S4", "B1", "D1", "D2"} <= metrics
    assert stored.pipeline_version == CFG["pipeline_version"]
    assert stored.config_hash == compute_hash(CFG)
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
    assert any("voice-only talk" in line for line in out["what_we_did_not_assess"])


def test_run_matches_api_runner_signature(upload, monkeypatch):
    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: full_slots())
    req = JobRequest(
        session_id="r1",
        video_path=Path(upload / "video.mp4"),
        pdf_path=Path(upload / "deck.pdf"),
        talk_type="deck",
        setting="class",
        slide_times=None,
        keep_media=False,
        metrics_only=True,
    )
    stages = []
    out = pipeline.run(req, lambda stage, frac: stages.append(stage))
    assert out["session_id"] == "r1" and out["context"] == "Class"
    assert stages[0] == "demux" and stages[-1] == "done"
