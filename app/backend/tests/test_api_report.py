from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.api import report, settings
from coach.config import load_config

EV = {
    "metric": "S1",
    "t_start": 0.0,
    "t_end": 1.0,
    "evidence_tier": "E2",
    "measurement_status": "M2",
    "pipeline_version": "0",
    "config_hash": "h",
}


def record(**kw):
    events = [
        {**EV, "id": "e1"},
        {**EV, "id": "e2", "metric": "S3", "measurement_status": "M3"},
        {**EV, "id": "e3", "shadow_ratings": [{"area": "introduction", "score": 3}]},
    ]
    d = {
        "session_id": "s1",
        "pipeline_version": "0",
        "config_hash": "h",
        "talk_type": "voice_only",
        "context": "class",
        "overall_score": None,
        "events": events,
        "shadow_ratings": [{"area": "conclusion", "score": 2}],
    }
    d.update(kw)
    return d


def client(result, status="done"):
    app = FastAPI()
    sessions = {"s1": SimpleNamespace(status=status, result=result)}
    app.state.jobs = SimpleNamespace(get=sessions.get)
    app.include_router(report.router, prefix="/api")
    return TestClient(app)


def test_report_has_null_overall_score_and_manifest():
    r = client(record(overall_score=None)).get("/api/report/s1")
    assert r.status_code == 200
    body = r.json()
    assert body["overall_score"] is None
    assert body["what_we_did_not_assess"]


def test_report_strips_shadow_and_m3():
    body = client(record()).get("/api/report/s1").json()
    assert "shadow_ratings" not in str(body)
    assert [e["id"] for e in body["events"]] == ["e1", "e3"]
    assert all(e["measurement_status"] != "M3" for e in body["events"])
    assert client(record()).get("/api/session/s1/json").json() == body


def test_report_includes_caveat_texts_from_config():
    from coach.config import load_config

    texts = load_config()[0]["caveats"]
    events = [
        {**EV, "id": "a", "metric": "S1", "caveat_key": "wpm_no_target"},
        {**EV, "id": "b", "metric": "S2"},  # key resolved from the metric
        {**EV, "id": "c", "metric": "S3", "measurement_status": "M3", "caveat_key": "filler_experimental"},
    ]
    body = client(record(events=events)).get("/api/session/s1/json").json()
    assert body["overall_score"] is None
    assert body["caveats"] == {
        "pause_descriptive": texts["pause_descriptive"],
        "wpm_no_target": texts["wpm_no_target"],
    }
    assert "filler_experimental" not in body["caveats"]  # M3 event was projected away
    assert client(record(events=events)).get("/api/report/s1").json()["caveats"] == body["caveats"]


def test_report_checklist_gets_labels_from_config():
    from coach.config import load_config

    labels = load_config()[0]["criteria"]["result_labels"]
    checklist = [
        {"criterion": "States the main point early.", "met": True, "claim_timestamps": [4.0, 12.5]},
        {"criterion": "Ends with a clear next step.", "met": False, "claim_timestamps": []},
    ]
    body = client(record(checklist=checklist, ai_tag="AI-written, unvalidated")).get("/api/report/s1").json()
    assert body["overall_score"] is None
    assert [c["criterion"] for c in body["checklist"]] == [c["criterion"] for c in checklist]
    assert [c["met"] for c in body["checklist"]] == [True, False]
    assert body["checklist_labels"] == {
        "heading": labels["heading"],
        "observed": labels["observed"],
        "not_observed": labels["not_observed"],
    }
    assert body["ai_tag"] == "AI-written, unvalidated"
    assert "ai_label" in body["caveats"]  # checklist-only payload still gets the AI caveat


def test_report_empty_checklist_has_no_labels():
    body = client(record()).get("/api/report/s1").json()
    assert body["checklist"] == []
    assert "checklist_labels" not in body
    assert body["overall_score"] is None


def test_report_not_ready_missing_and_bad_shape():
    assert client(None, status="running").get("/api/report/s1").status_code == 409
    assert client(record()).get("/api/report/zzz").status_code == 404
    assert client({"junk": 1}).get("/api/report/s1").status_code == 500


def test_settings_router_is_separate_from_report():
    assert not any(r.path.startswith("/settings") for r in report.router.routes)
    assert settings.router.routes


# ---- #298: the report records which model wrote the AI notes
FAKE_KEY = "test-key-123"


def _run(tmp_path, **slot_kw):
    from coach.config import load_config
    from coach.pipeline import PipelineInputs, Slots, run_pipeline
    from coach.testing import fakes

    up = tmp_path / "uploads" / "r1"
    up.mkdir(parents=True)
    (up / "video.mp4").write_bytes(b"x")
    slots = Slots(demuxer=fakes.FakeDemuxer(), transcriber=fakes.FakeTranscriber(), **slot_kw)
    inputs = PipelineInputs(media_path=str(up / "video.mp4"), upload_dir=up.parent)
    return run_pipeline("r1", inputs, slots, load_config()[0])


def _get_json(result):
    r = client(result).get("/api/session/s1/json")
    assert r.status_code == 200
    return r


def test_report_records_model_that_wrote_the_notes(tmp_path):
    from coach.testing import fakes

    class KeyedFake(fakes.FakeLLM):
        _key = FAKE_KEY  # held by the adapter, must never be serialised

    r = _get_json(_run(tmp_path, llm=KeyedFake(), llm_provider="gemini"))
    llm = r.json()["llm"]
    assert llm == {"provider": "gemini", "model": "fake-llm", "prompt_version": "fake-0"}
    assert llm["provider"] != ""
    assert FAKE_KEY not in r.text
    assert r.json()["overall_score"] is None


def test_report_without_provider_id_records_no_llm_not_empty_string(tmp_path):
    from coach.testing import fakes

    assert _get_json(_run(tmp_path, llm=fakes.FakeLLM())).json()["llm"] is None


def test_report_without_llm_has_null_llm(tmp_path):
    for reason in ("metrics_only", "no_key", "provider_error"):
        r = _get_json(_run(tmp_path / reason, llm=None, llm_reason=reason))
        assert r.json()["llm"] is None


def test_report_carries_legend_copy_from_config():
    body = client(record()).get("/api/report/s1").json()
    assert body["legend"] == load_config()[0]["legend"]
    assert body["legend"]["reasons"]["wrists_not_in_frame_or_low_visibility"]


def test_sample_fixture_legend_matches_config():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "frontend/components/profile/fixtures/real1-report.json"
    sample = json.loads(path.read_text(encoding="utf-8"))
    assert sample["legend"] == load_config()[0]["legend"]
    for line in sample["what_we_did_not_assess"]:
        assert " " in line  # sentences, never raw keys
