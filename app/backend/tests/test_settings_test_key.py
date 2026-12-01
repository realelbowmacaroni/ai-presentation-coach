"""POST /api/settings/test-key: one minimal call, no retry, key never exposed. Fakes only."""

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.analyzers.llm_byok import LLMTransportError
from coach.api import settings
from coach.config import load_config

KEY = "fake-key-not-real-0123456789"
COPY = load_config()[0]["settings"]["test_key"]["copy"]


def keyed_client(transport, *, key=KEY, metrics_only=False):
    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    app.state.llm_transport = transport
    c = TestClient(app)
    body = {
        "keep_media_default": False,
        "metrics_only": metrics_only,
        "llm_provider": "gemini",
    }
    if key:
        body["api_key"] = key
    c.put("/api/settings", json=body)
    return c


def ok_transport(calls):
    def transport(url, headers, body, timeout):
        calls.append((url, body))
        return {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}

    return transport


def failing(calls, status=None, quota=False, transient=False):
    def transport(url, headers, body, timeout):
        calls.append(url)
        raise LLMTransportError("x", status=status, quota=quota, transient=transient)

    return transport


def test_works_with_one_call_and_only_ok_and_reason():
    calls = []
    r = keyed_client(ok_transport(calls)).post("/api/settings/test-key")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "reason": "ok"}
    assert len(calls) == 1
    assert KEY not in r.text and KEY not in str(calls[0][1])
    assert calls[0][1]["generationConfig"]["maxOutputTokens"] <= 100


def test_unexpected_reply_shape_still_means_the_key_was_accepted():
    c = keyed_client(lambda *a: {"unexpected": True})
    assert c.post("/api/settings/test-key").json() == {"ok": True, "reason": "ok"}


@pytest.mark.parametrize(
    ("status", "quota", "transient", "reason"),
    [
        (401, False, False, "bad_key"),
        (403, False, False, "bad_key"),
        (402, False, False, "no_credit"),
        (429, True, False, "no_credit"),
        (503, False, False, "busy"),
        (429, False, False, "busy"),
        (None, False, True, "busy"),
        (400, False, False, "provider_error"),
        (None, False, False, "provider_error"),
    ],
)
def test_failures_are_classified_after_exactly_one_transport_call(status, quota, transient, reason):
    calls = []
    c = keyed_client(failing(calls, status=status, quota=quota, transient=transient))
    r = c.post("/api/settings/test-key")
    assert r.json() == {"ok": False, "reason": reason}
    assert len(calls) == 1  # no retry, even for a transient failure
    assert KEY not in r.text


def test_metrics_only_is_refused_with_zero_calls():
    calls = []
    c = keyed_client(ok_transport(calls), metrics_only=True)
    assert c.post("/api/settings/test-key").json() == {"ok": False, "reason": "metrics_only"}
    assert calls == []


def test_no_saved_key_makes_no_call():
    calls = []
    c = keyed_client(ok_transport(calls), key=None)
    assert c.post("/api/settings/test-key").json() == {"ok": False, "reason": "no_key"}
    assert calls == []


def test_key_never_in_response_or_logs(caplog):
    caplog.set_level(logging.DEBUG)
    calls = []
    r = keyed_client(failing(calls, status=401)).post("/api/settings/test-key")
    assert KEY not in r.text and KEY not in caplog.text


def test_copy_for_every_reason_is_served_with_settings():
    c = keyed_client(ok_transport([]))
    served = c.get("/api/settings").json()["test_key_copy"]
    assert served["reasons"] == COPY
    for reason in ("ok", "metrics_only", "no_key", "busy", "no_credit", "bad_key", "provider_error"):
        assert COPY[reason]
    assert served["button"] and served["unsaved_provider"] and served["failed_to_run"]
