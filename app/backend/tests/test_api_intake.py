import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from coach import pipeline
from coach.api import app as app_mod
from coach.api.app import create_app
from coach.config import load_config
from coach.pipeline import Slots
from coach.storage.store import EventStore
from coach.testing import fakes

PDF = b"%PDF-1.4\n%fake\n"


def make(tmp_path, runner=None, static=None):
    calls = []

    def fake(req, progress):
        calls.append(req)
        progress("demux", 0.5)
        return {"session_id": req.session_id}

    app = create_app(
        runner=runner or fake,
        upload_dir=tmp_path / "up",
        static_dir=static or tmp_path / "none",
        run_async=False,
    )
    return TestClient(app), app, calls


def form(**kw):
    d = {"consent": "1", "setting": "class"}
    d.update(kw)
    return d


def test_intake_accepts_video_only(tmp_path):
    c, _, calls = make(tmp_path)
    r = c.post("/api/intake", data=form(), files={"video": ("talk.mp4", b"vid", "video/mp4")})
    assert r.status_code == 200
    sid = r.json()["session_id"]
    assert calls[0].talk_type == "voice_only" and calls[0].pdf_path is None
    s = c.get(f"/api/session/{sid}/status").json()
    assert s["status"] == "done" and s["error"] is None
    assert not (tmp_path / "up" / sid).exists()  # raw media deleted by default


def test_intake_accepts_video_and_pdf(tmp_path):
    c, _, calls = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(delivery_override="Demo"),
        files={
            "video": ("t.mov", b"v", "video/quicktime"),
            "pdf": ("d.pdf", PDF, "application/pdf"),
        },
    )
    assert r.status_code == 200
    req = calls[0]
    assert req.talk_type == "deck" and req.pdf_path is not None
    assert req.delivery_override == "demo"


def test_keep_media_keeps_video_drops_pdf(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(keep_media="1"),
        files={"video": ("t.mp4", b"v", "video/mp4"), "pdf": ("d.pdf", PDF, "application/pdf")},
    )
    d = tmp_path / "up" / r.json()["session_id"]
    assert (d / "video.mp4").exists() and not (d / "deck.pdf").exists()


def test_media_head_matches_get(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(keep_media="1"),
        files={"video": ("t.mp4", b"video-bytes", "video/mp4")},
    )
    url = f"/api/session/{r.json()['session_id']}/media"
    got = c.get(url)
    head = c.head(url)
    assert got.status_code == head.status_code == 200
    assert head.content == b""
    for h in ("content-length", "accept-ranges", "content-type"):
        assert head.headers[h] == got.headers[h]


def test_media_head_404_when_not_kept(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post("/api/intake", data=form(), files={"video": ("t.mp4", b"v", "video/mp4")})
    url = f"/api/session/{r.json()['session_id']}/media"
    assert c.get(url).status_code == 404
    assert c.head(url).status_code == 404
    assert c.head("/api/session/nope/media").status_code == 404


def test_rejects_bad_type(tmp_path):
    c, _, calls = make(tmp_path)
    r = c.post("/api/intake", data=form(), files={"video": ("a.exe", b"x", "application/zip")})
    assert r.status_code == 415
    r = c.post(
        "/api/intake",
        data=form(),
        files={
            "video": ("a.mp4", b"x", "video/mp4"),
            "pdf": ("d.pdf", b"not pdf", "application/pdf"),
        },
    )
    assert r.status_code == 415
    assert calls == []


def test_requires_consent_and_valid_fields(tmp_path):
    c, _, calls = make(tmp_path)
    f = {"video": ("a.mp4", b"x", "video/mp4")}
    assert c.post("/api/intake", data={"setting": "class"}, files=f).status_code == 400
    assert c.post("/api/intake", data=form(setting="zzz"), files=f).status_code == 422
    assert c.post("/api/intake", data=form(talk_type="zzz"), files=f).status_code == 422
    assert c.post("/api/intake", data=form(delivery_override="x"), files=f).status_code == 422
    assert calls == []


def test_job_error_is_reported(tmp_path):
    def boom(req, progress):
        raise RuntimeError("secret detail")

    c, _, _ = make(tmp_path, runner=boom)
    r = c.post("/api/intake", data=form(), files={"video": ("a.mp4", b"x", "video/mp4")})
    s = c.get(f"/api/session/{r.json()['session_id']}/status").json()
    assert s["status"] == "error" and "secret" not in (s["error"] or "")


def test_background_thread_runs(tmp_path):
    app = create_app(runner=lambda req, p: {}, upload_dir=tmp_path / "u", static_dir=tmp_path / "n")
    c = TestClient(app)
    r = c.post("/api/intake", data=form(), files={"video": ("a.mp4", b"x", "video/mp4")})
    sid = r.json()["session_id"]
    for _ in range(100):
        if c.get(f"/api/session/{sid}/status").json()["status"] == "done":
            break
        time.sleep(0.02)
    assert c.get(f"/api/session/{sid}/status").json()["status"] == "done"


def test_unknown_session_404(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.get("/api/session/nope/status").status_code == 404


def test_app_binds_localhost_only(tmp_path, monkeypatch):
    import sys
    import types

    uvicorn = types.ModuleType("uvicorn")
    monkeypatch.setitem(sys.modules, "uvicorn", uvicorn)
    assert app_mod.HOST == "127.0.0.1"
    assert create_app(upload_dir=tmp_path).state.host == "127.0.0.1"
    seen = {}
    uvicorn.run = lambda app, host, port: seen.update(host=host)
    app_mod.main()
    assert seen["host"] == "127.0.0.1"


def test_serves_static_export_when_present(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "index.html").write_text("<h1>hi</h1>")
    c, _, _ = make(tmp_path, static=out)
    assert "hi" in c.get("/").text
    assert c.get("/api/session/x/status").status_code == 404


@pytest.mark.parametrize("value", ["props", "Props", " MIXED "])
def test_delivery_override_is_case_insensitive_and_stored_lowercase(tmp_path, value):
    c, _, calls = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(delivery_override=value),
        files={"video": ("a.mp4", b"x", "video/mp4")},
    )
    assert r.status_code == 200
    assert calls[0].delivery_override == value.strip().lower()


def test_delivery_override_empty_is_none_and_invalid_is_422(tmp_path):
    c, _, calls = make(tmp_path)
    f = {"video": ("a.mp4", b"x", "video/mp4")}
    assert c.post("/api/intake", data=form(delivery_override="bogus"), files=f).status_code == 422
    assert calls == []
    assert c.post("/api/intake", data=form(delivery_override=""), files=f).status_code == 200
    assert calls[0].delivery_override is None


def test_legacy_slide_times_field_is_ignored(tmp_path):
    c, _, calls = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(slide_times="0, 0:40, 1:35"),
        files={"video": ("a.mp4", b"x", "video/mp4")},
    )
    assert r.status_code == 200
    assert not hasattr(calls[0], "slide_times")


def test_goal_missing_or_blank_is_none(tmp_path):
    c, _, calls = make(tmp_path)
    f = {"video": ("t.mp4", b"v", "video/mp4")}
    assert c.post("/api/intake", data=form(), files=f).status_code == 200
    assert c.post("/api/intake", data=form(goal="   "), files=f).status_code == 200
    assert [r.goal for r in calls] == [None, None]
    assert calls[0].talk_type == "voice_only" and calls[0].setting == "class"


def test_goal_is_stored_trimmed(tmp_path):
    c, _, calls = make(tmp_path)
    f = {"video": ("t.mp4", b"v", "video/mp4")}
    assert c.post("/api/intake", data=form(goal="  Teach the basics  "), files=f).status_code == 200
    assert calls[0].goal == "Teach the basics"


def test_goal_over_configured_limit_is_422_and_runner_not_called(tmp_path):
    limit = int(load_config()[0]["intake"]["goal_max_chars"])
    c, _, calls = make(tmp_path)
    f = {"video": ("t.mp4", b"v", "video/mp4")}
    ok = c.post("/api/intake", data=form(goal="x" * limit), files=f)
    assert ok.status_code == 200
    calls.clear()
    r = c.post("/api/intake", data=form(goal="x" * (limit + 1)), files=f)
    assert r.status_code == 422
    assert "too long" in r.json()["detail"]
    assert calls == []


# ---- approved criteria (#167) ----

CRIT = load_config()[0]["criteria"]


def post_criteria(c, raw, **kw):
    data = form(**kw)
    if raw is not None:
        data["approved_criteria"] = raw
    return c.post("/api/intake", data=data, files={"video": ("t.mp4", b"v", "video/mp4")})


def test_approved_criteria_reach_job_request_stripped(tmp_path):
    c, _, calls = make(tmp_path)
    r = post_criteria(c, json.dumps(["  Opens with a question ", "Names the audience"]))
    assert r.status_code == 200
    assert calls[0].approved_criteria == ("Opens with a question", "Names the audience")


def test_no_criteria_is_empty_tuple_and_goal_never_fills_it(tmp_path):
    c, _, calls = make(tmp_path)
    for raw in (None, "", "  ", "[]"):
        assert post_criteria(c, raw).status_code == 200
    assert post_criteria(c, None, goal="Open with a hook. Close well.").status_code == 200
    assert [r.approved_criteria for r in calls] == [()] * 5
    assert calls[-1].goal == "Open with a hook. Close well."


def test_criteria_count_limit_from_config(tmp_path):
    mx = int(CRIT["max_items"])
    c, _, calls = make(tmp_path)
    assert post_criteria(c, json.dumps([f"c{i}" for i in range(mx)])).status_code == 200
    calls.clear()
    r = post_criteria(c, json.dumps([f"c{i}" for i in range(mx + 1)]))
    assert r.status_code == 422 and calls == []


def test_criterion_length_limit_from_config(tmp_path):
    mc = int(CRIT["max_chars_per_item"])
    c, _, calls = make(tmp_path)
    assert post_criteria(c, json.dumps(["x" * mc])).status_code == 200
    calls.clear()
    assert post_criteria(c, json.dumps(["x" * (mc + 1)])).status_code == 422
    assert calls == []


@pytest.mark.parametrize(
    "raw",
    ["not json", '{"a": 1}', '"text"', "[1, 2]", '["ok", null]', '["ok", "   "]', '[""]'],
)
def test_bad_criteria_shapes_are_422_and_nothing_is_saved(tmp_path, raw):
    c, _, calls = make(tmp_path)
    r = post_criteria(c, raw)
    assert r.status_code == 422 and calls == []
    # No per-session folder is created.
    up = tmp_path / "up"
    assert not up.exists() or not any(p.is_dir() for p in up.iterdir())


def test_only_approved_items_reach_slot_g(tmp_path, monkeypatch):
    class RecordingLLM(fakes.FakeLLM):
        def __init__(self):
            self.requests = []

        def run(self, request):
            self.requests.append(request)
            return super().run(request)

    llm = RecordingLLM()
    slots = Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=fakes.FakePose(),
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=llm,
    )
    monkeypatch.setattr(pipeline, "default_slots", lambda cfg, mo: slots)
    real = pipeline.run_pipeline

    def with_store(run_id, inp, slots, config, **kw):
        return real(run_id, inp, slots, config, store=EventStore(tmp_path / "t.db"), **kw)

    monkeypatch.setattr(pipeline, "run_pipeline", with_store)

    seen = []

    def capture(req, progress):
        seen.append(req)
        return {"session_id": req.session_id}

    c, _, _ = make(tmp_path, runner=capture)
    r = post_criteria(
        c, json.dumps(["Opens with a question"]), goal="Secret rubric text for the speaker"
    )
    assert r.status_code == 200
    media = tmp_path / "media"
    media.mkdir()
    (media / "video.mp4").write_bytes(b"x")
    (media / "deck.pdf").write_bytes(b"y")
    job = replace(
        seen[0],
        video_path=media / "video.mp4",
        pdf_path=media / "deck.pdf",
        talk_type="deck",
        metrics_only=False,
    )
    assert job.goal == "Secret rubric text for the speaker"
    pipeline.run(job)
    assert [r.criteria for r in llm.requests] == [("Opens with a question",)]
    assert "Secret rubric" not in repr(llm.requests)


def _save_settings(c, metrics_only):
    r = c.put("/api/settings", json={"keep_media_default": False, "metrics_only": metrics_only})
    assert r.status_code == 200 and r.json()["metrics_only"] is metrics_only


def test_saved_metrics_only_setting_applies_to_uploads(tmp_path):
    # #221: the Settings switch must stop Slot G even when the form omits the field.
    c, _, calls = make(tmp_path)
    _save_settings(c, True)
    r = c.post("/api/intake", data=form(), files={"video": ("talk.mp4", b"vid", "video/mp4")})
    assert r.status_code == 200
    assert calls[0].metrics_only is True


def test_uploads_send_by_default_only_when_both_switches_are_off(tmp_path):
    c, _, calls = make(tmp_path)
    _save_settings(c, False)
    files = {"video": ("talk.mp4", b"vid", "video/mp4")}
    c.post("/api/intake", data=form(), files=files)
    c.post("/api/intake", data=form(metrics_only="1"), files=files)
    assert [req.metrics_only for req in calls] == [False, True]


def test_sessions_lists_finished_jobs_from_memory_and_a_fresh_app_lists_none(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.get("/api/sessions").json() == {"sessions": []}
    first = c.post("/api/intake", files={"video": ("t.mp4", b"v")}, data=form()).json()["session_id"]
    second = c.post("/api/intake", files={"video": ("t.mp4", b"v")}, data=form()).json()["session_id"]
    assert c.get("/api/sessions").json() == {"sessions": [second, first]}  # newest first
    # A new app (a backend restart) keeps no reports, even with the same upload folder.
    c2, _, _ = make(tmp_path)
    assert c2.get("/api/sessions").json() == {"sessions": []}
    assert c2.get(f"/api/session/{first}/status").status_code == 404


def test_delete_session_route_is_gone(tmp_path):
    c, _, _ = make(tmp_path)
    sid = c.post("/api/intake", files={"video": ("t.mp4", b"v")}, data=form()).json()["session_id"]
    # No route matches DELETE /api/session/<id> (only sub-paths like /status exist), so it is 404.
    assert c.delete(f"/api/session/{sid}").status_code == 404
    assert c.get("/api/sessions").json() == {"sessions": [sid]}
