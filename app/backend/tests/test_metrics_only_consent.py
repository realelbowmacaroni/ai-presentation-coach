"""#255: continuing past consent with the box unticked must not switch a saved Metrics-Only off."""

from fastapi.testclient import TestClient

from coach.api.app import create_app


def make(tmp_path):
    calls = []

    def fake(req, progress):
        calls.append(req)
        return {"session_id": req.session_id}

    app = create_app(
        runner=fake,
        upload_dir=tmp_path / "up",
        static_dir=tmp_path / "none",
        run_async=False,
    )
    return TestClient(app), calls


def save_setting_on(c):
    r = c.put("/api/settings", json={"keep_media_default": False, "metrics_only": True})
    assert r.status_code == 200
    assert c.get("/api/settings").json()["metrics_only"] is True


def test_unticked_consent_keeps_saved_metrics_only(tmp_path):
    c, _ = make(tmp_path)
    save_setting_on(c)
    r = c.post("/api/consent", json={"version": "v1", "metrics_only": False})
    assert r.status_code == 200
    assert r.json()["metrics_only"] is False
    assert c.get("/api/settings").json()["metrics_only"] is True


def test_intake_after_unticked_consent_is_metrics_only(tmp_path):
    c, calls = make(tmp_path)
    save_setting_on(c)
    c.post("/api/consent", json={"version": "v1", "metrics_only": False})
    r = c.post(
        "/api/intake",
        data={"consent": "1", "setting": "class"},
        files={"video": ("talk.mp4", b"vid", "video/mp4")},
    )
    assert r.status_code == 200
    assert calls[0].metrics_only is True
