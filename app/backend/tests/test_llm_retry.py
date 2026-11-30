"""Retry, fallback model and failure classes for the BYOK adapter. Nothing is networked or slept."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.analyzers.llm_byok import (
    ByokLLM,
    LLMTransportError,
    classify_error,
    is_transient,
)
from coach.api.criteria import router
from coach.config import load_config
from coach.slots import CriteriaDraftRequest

KEY = "sk-test-secret-123"
OK = {"candidates": [{"content": {"parts": [{"text": json.dumps({"criteria": ["Opens with a question"]})}]}}]}
CRIT = CriteriaDraftRequest("goal", 5, 100)


def err(status, **kw):
    return LLMTransportError(f"provider returned HTTP {status}", status=status, **kw)


class Script:
    """Transport that yields queued outcomes (exceptions are raised) and records models."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.urls = []

    def __call__(self, url, headers, body, timeout):
        self.urls.append(url)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def make(script, **kw):
    sleeps = []
    llm = ByokLLM(
        "gemini", "main", KEY, transport=script, sleep=sleeps.append,
        fallback_model=kw.pop("fallback_model", "lite"),
        retry={"attempts": 3, "base_delay_s": 1, "max_total_wait_s": 15}, **kw,
    )
    return llm, sleeps


def test_retries_503_then_succeeds_with_backoff():
    s = Script(err(503), err(503), OK)
    llm, sleeps = make(s)
    res = llm.draft_criteria(CRIT)
    assert res.criteria == ("Opens with a question",)
    assert res.model == "main" and len(s.urls) == 3
    assert sleeps == [1, 2]


def test_retry_after_header_is_honoured_and_total_wait_capped():
    s = Script(err(429, retry_after=7), err(503, retry_after=60), OK)
    llm, sleeps = make(s)
    llm.draft_criteria(CRIT)
    assert sleeps == [7, 8]  # second wait is clipped to the 15 s budget


def test_timeouts_are_retried():
    s = Script(LLMTransportError("provider request failed", transient=True), OK)
    llm, sleeps = make(s)
    assert llm.draft_criteria(CRIT).criteria
    assert len(sleeps) == 1


def test_fallback_model_used_after_primary_keeps_failing():
    s = Script(err(503), err(503), err(503), OK)
    llm, _ = make(s)
    res = llm.draft_criteria(CRIT)
    assert res.model == "lite"
    assert [u.split("/models/")[1].split(":")[0] for u in s.urls] == ["main"] * 3 + ["lite"]


def test_no_fallback_configured_raises_after_attempts():
    s = Script(err(503), err(503), err(503))
    llm, _ = make(s, fallback_model=None)
    with pytest.raises(LLMTransportError):
        llm.draft_criteria(CRIT)
    assert len(s.urls) == 3


def test_no_retry_and_no_fallback_on_insufficient_quota():
    s = Script(err(429, quota=True))
    llm, sleeps = make(s)
    with pytest.raises(LLMTransportError):
        llm.draft_criteria(CRIT)
    assert len(s.urls) == 1 and sleeps == []


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_non_transient_statuses_not_retried(status):
    s = Script(err(status))
    llm, _ = make(s)
    with pytest.raises(LLMTransportError):
        llm.draft_criteria(CRIT)
    assert len(s.urls) == 1


def test_classification():
    assert classify_error(err(401)) == "bad_key"
    assert classify_error(err(403)) == "bad_key"
    assert classify_error(err(429, quota=True)) == "out_of_credit"
    assert classify_error(err(429)) == "provider_busy"
    assert classify_error(err(503)) == "provider_busy"
    assert classify_error(err(400)) == "provider_error"
    assert classify_error(ValueError("x")) == "provider_error"
    assert is_transient(err(502)) and not is_transient(err(429, quota=True))


def test_final_failure_logs_one_safe_warning(caplog):
    s = Script(err(503), err(503), err(503), err(503))
    llm, _ = make(s)
    with caplog.at_level(logging.WARNING), pytest.raises(LLMTransportError):
        llm.draft_criteria(CRIT)
    lines = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(lines) == 1
    assert "provider=gemini" in lines[0] and "status=503" in lines[0] and "provider_busy" in lines[0]
    assert KEY not in lines[0]


# ---------------------------------------------------------------- criteria draft


class Failing:
    def __init__(self, exc):
        self.exc = exc

    def draft_criteria(self, request):
        raise self.exc


def draft(exc):
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.state.llm_factory = lambda config: Failing(exc)
    return TestClient(app).post("/api/criteria/draft", json={"goal": "Open with a hook."}).json()


@pytest.mark.parametrize(
    ("exc", "reason"),
    [
        (err(503), "provider_busy"),
        (err(429, quota=True), "out_of_credit"),
        (err(401), "bad_key"),
        (RuntimeError("boom"), "provider_error"),
    ],
)
def test_draft_returns_specific_reason_and_copy(exc, reason):
    body = draft(exc)
    copy = load_config()[0]["criteria"]["unavailable_copy"][reason]
    assert body["available"] is False and body["reason"] == reason
    assert body["message"].startswith(copy.split("{provider}")[0])
    assert "boom" not in body["message"] and "HTTP" not in body["message"]
