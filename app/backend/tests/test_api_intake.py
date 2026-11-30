import time

import pytest
from fastapi.testclient import TestClient

from coach.api import app as app_mod
from coach.api.app import create_app
from coach.config import load_config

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
        data=form(t_start_offset_s="12.5", delivery_override="Demo"),
        files={
            "video": ("t.mov", b"v", "video/quicktime"),
            "pdf": ("d.pdf", PDF, "application/pdf"),
        },
    )
    assert r.status_code == 200
    req = calls[0]
    assert req.talk_type == "deck" and req.pdf_path is not None
    assert req.t_start_offset_s == 12.5 and req.delivery_override == "demo"


def test_keep_media_keeps_video_drops_pdf(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post(
        "/api/intake",
        data=form(keep_media="1"),
        files={"video": ("t.mp4", b"v", "video/mp4"), "pdf": ("d.pdf", PDF, "application/pdf")},
    )
    d = tmp_path / "up" / r.json()["session_id"]
    assert (d / "video.mp4").exists() and not (d / "deck.pdf").exists()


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
    assert c.post("/api/intake", data=form(t_start_offset_s="-1"), files=f).status_code == 422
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
