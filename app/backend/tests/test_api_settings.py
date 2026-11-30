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


# ---- POST /settings/test-key -------------------------------------------------

import logging

import pytest

from coach.analyzers.llm_byok import LLMTransportError
from coach.config import load_config

TEST_COPY = load_config()[0]["llm"]["test_key"]["copy"]


def keyed_client(transport, *, key=KEY, metrics_only=False):
    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    app.state.llm_transport = transport
    c = TestClient(app)
    c.put(
        "/api/settings",
        json={
            "keep_media_default": False,
            "metrics_only": metrics_only,
            "llm_provider": "gemini",
            **({"api_key": key} if key else {}),
        },
    )
    return c


def ok_transport(calls):
    def transport(url, headers, body, timeout):
        calls.append((url, body))
        return {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}

    return transport


def failing(status=None, quota=False, transient=False):
    def transport(url, headers, body, timeout):
        raise LLMTransportError("x", status=status, quota=quota, transient=transient)

    return transport


def test_test_key_works_and_sends_nothing_but_the_tiny_prompt():
    calls = []
    c = keyed_client(ok_transport(calls))
    r = c.post("/api/settings/test-key")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["reason"] == "ok"
    assert body["message"] == TEST_COPY["ok"].format(provider="Google Gemini")
    assert len(calls) == 1
    assert KEY not in r.text and KEY not in str(calls[0][1])
    assert calls[0][1]["generationConfig"]["maxOutputTokens"] <= 100


def test_test_key_metrics_only_blocks_any_provider_call():
    calls = []
    c = keyed_client(ok_transport(calls), metrics_only=True)
    r = c.post("/api/settings/test-key")
    assert r.json()["ok"] is False and r.json()["reason"] == "metrics_only"
    assert calls == []


def test_test_key_without_a_saved_key_makes_no_call():
    calls = []
    c = keyed_client(ok_transport(calls), key=None)
    r = c.post("/api/settings/test-key")
    assert r.json()["ok"] is False and r.json()["reason"] == "no_key"
    assert calls == []


@pytest.mark.parametrize(
    ("transport", "reason"),
    [
        (failing(status=401), "bad_key"),
        (failing(status=403), "bad_key"),
        (failing(status=402), "out_of_credit"),
        (failing(status=429, quota=True), "out_of_credit"),
        (failing(status=429), "provider_busy"),
        (failing(status=503), "provider_busy"),
        (failing(transient=True), "provider_busy"),
        (failing(status=400), "provider_error"),
        (failing(), "provider_error"),
    ],
)
def test_test_key_classifies_failures_with_config_copy(transport, reason):
    c = keyed_client(transport)
    r = c.post("/api/settings/test-key")
    body = r.json()
    assert body["ok"] is False and body["reason"] == reason
    assert body["message"] == TEST_COPY[reason].format(provider="Google Gemini")
    assert KEY not in r.text


def test_test_key_never_logs_or_returns_the_key(caplog):
    caplog.set_level(logging.DEBUG)
    c = keyed_client(failing(status=401))
    r = c.post("/api/settings/test-key")
    assert KEY not in r.text and KEY not in caplog.text
