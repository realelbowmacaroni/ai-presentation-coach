from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.api import settings

KEY = "sk-secret-1234567890abcd"


def client():
    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    return TestClient(app)


def test_settings_never_returns_full_key():
    c = client()
    r = c.put(
        "/api/settings",
        json={"keep_media_default": True, "metrics_only": False, "api_key": KEY},
    )
    assert r.status_code == 200
    got = c.get("/api/settings")
    assert KEY not in r.text and KEY not in got.text
    body = got.json()
    assert body["api_key_set"] is True and body["api_key_masked"].endswith(KEY[-4:])
    assert body["keep_media_default"] is True
    # omitting api_key leaves it; empty string clears it
    c.put("/api/settings", json={"keep_media_default": False, "metrics_only": False})
    assert c.get("/api/settings").json()["api_key_set"] is True
    c.put("/api/settings", json={"keep_media_default": False, "metrics_only": False, "api_key": ""})
    assert c.get("/api/settings").json()["api_key_masked"] is None


def test_consent_recorded_with_version():
    c = client()
    r = c.post("/api/consent", json={"version": "v1", "metrics_only": True})
    assert r.status_code == 200
    assert r.json()["version"] == "v1" and r.json()["recorded_at"]
    assert c.get("/api/settings").json()["metrics_only"] is True
    assert c.post("/api/consent", json={"version": " "}).status_code == 422
    assert c.post("/api/consent", json={}).status_code == 422
