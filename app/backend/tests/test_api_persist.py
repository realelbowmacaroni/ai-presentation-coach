from fastapi.testclient import TestClient

from coach.api.app import create_app

EV = {
    "metric": "S1",
    "t_start": 0.0,
    "t_end": 1.0,
    "evidence_tier": "E2",
    "measurement_status": "M2",
    "pipeline_version": "0",
    "config_hash": "h",
}


def runner(req, progress):
    return {
        "session_id": req.session_id,
        "pipeline_version": "0",
        "config_hash": "h",
        "talk_type": req.talk_type,
        "context": req.setting,
        "overall_score": None,
        "events": [
            {**EV, "id": "e1"},
            {**EV, "id": "e2", "metric": "S3", "measurement_status": "M3"},
            {**EV, "id": "e3", "shadow_ratings": [{"area": "introduction", "score": 3}]},
        ],
        "shadow_ratings": [{"area": "conclusion", "score": 2}],
    }


def make(tmp_path):
    app = create_app(
        runner=runner, upload_dir=tmp_path / "up", static_dir=tmp_path / "none", run_async=False
    )
    return TestClient(app)


def intake(c, **kw):
    data = {"consent": "1", "setting": "class", **kw}
    r = c.post("/api/intake", data=data, files={"video": ("t.mp4", b"vid", "video/mp4")})
    assert r.status_code == 200
    return r.json()["session_id"]


def test_report_survives_restart_and_stays_firewalled(tmp_path):
    first = make(tmp_path)
    sid = intake(first)
    before = first.get(f"/api/session/{sid}/json").json()

    second = make(tmp_path)  # a fresh app instance: nothing in memory
    assert second.get(f"/api/session/{sid}/status").json()["status"] == "done"
    after = second.get(f"/api/session/{sid}/json").json()
    assert after == before
    assert after["overall_score"] is None
    assert "shadow_ratings" not in str(after)
    assert [e["id"] for e in after["events"]] == ["e1", "e3"]
    assert second.get("/api/sessions").json() == {"sessions": [sid]}


def test_kept_media_survives_restart(tmp_path):
    sid = intake(make(tmp_path), keep_media="1")
    second = make(tmp_path)
    assert second.get(f"/api/session/{sid}/media").content == b"vid"


def test_delete_removes_result_and_media(tmp_path):
    c = make(tmp_path)
    sid = intake(c, keep_media="1")
    assert (tmp_path / "up" / sid).exists()
    assert c.delete(f"/api/session/{sid}").status_code == 204
    assert not (tmp_path / "up" / sid).exists()
    for client in (c, make(tmp_path)):
        assert client.get(f"/api/session/{sid}/json").status_code == 404
        assert client.get(f"/api/session/{sid}/media").status_code == 404
    assert c.delete(f"/api/session/{sid}").status_code == 404
    assert c.get("/api/sessions").json() == {"sessions": []}


def test_delete_rejects_bad_ids(tmp_path):
    c = make(tmp_path)
    assert c.delete("/api/session/..").status_code == 404
    assert (tmp_path / "up").exists()
