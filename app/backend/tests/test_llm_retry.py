"""Retry, failure classes and answering-model record for the BYOK adapter (Slot G).

Nothing is networked or slept: transports are fakes and the sleep function is injected.
The retry numbers come from thresholds.yaml; there is no fallback model (one model per run).
"""

from __future__ import annotations

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach import pipeline
from coach.analyzers.llm_byok import (
    ByokLLM,
    LLMTransportError,
    MetricsOnlyError,
    classify_error,
    is_transient,
)
from coach.api.criteria import router
from coach.config import load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.slots import CriteriaDraftRequest, LLMRequest
from coach.testing import fakes

CFG = load_config()[0]
RETRY = CFG["llm"]["retry"]
KEY = "fake-key-not-real-123"
OBS = {"observations": [], "shadow_ratings": [], "checklist": []}
OK = {"candidates": [{"content": {"parts": [{"text": json.dumps(OBS)}]}}]}
OK_CRIT = {
    "candidates": [
        {"content": {"parts": [{"text": json.dumps({"criteria": ["Opens with a question"]})}]}}
    ]
}
CRIT = CriteriaDraftRequest("goal", 5, 100)
REQ = LLMRequest(
    transcript="[0.0] hello there", metrics={}, criteria=(), slide_timeline=(), duration_s=5.0
)


def err(status, **kw):
    return LLMTransportError(f"provider returned HTTP {status}", status=status, **kw)


class Script:
    """Transport that yields queued outcomes (exceptions are raised) and records calls."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append(url)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def make(script, **kw):
    sleeps = []
    llm = ByokLLM(
        "gemini",
        "main-model",
        KEY,
        transport=script,
        sleep=sleeps.append,
        prompt_version="obs-test",
        retry=RETRY,
        **kw,
    )
    return llm, sleeps


def test_retry_numbers_come_from_config():
    assert RETRY["attempts"] >= 2 and RETRY["base_delay_s"] > 0 and RETRY["max_total_wait_s"] > 0
    assert ByokLLM.from_config(CFG, KEY).retry["attempts"] == RETRY["attempts"]
    assert ByokLLM("gemini", "m", KEY).retry["attempts"] == 1  # no config, no retry


def test_transient_then_success_retries_once_and_uses_answer():
    s = Script(err(503), OK)
    llm, sleeps = make(s)
    res = llm.run(REQ)
    assert len(s.calls) == 2
    assert sleeps == [RETRY["base_delay_s"]]
    assert res.payload["observations"] == []


def test_backoff_doubles_and_total_wait_is_capped():
    s = Script(err(429), err(503), OK)
    llm, sleeps = make(s)
    llm.run(REQ)
    assert sleeps[0] == RETRY["base_delay_s"]
    assert sleeps[1] == min(RETRY["base_delay_s"] * 2, RETRY["max_total_wait_s"] - sleeps[0])


def test_retry_after_is_honoured_but_capped():
    s = Script(err(429, retry_after=7), err(503, retry_after=600), OK)
    llm, sleeps = make(s)
    llm.run(REQ)
    assert sleeps[0] == min(7, RETRY["max_total_wait_s"])
    assert sum(sleeps) <= RETRY["max_total_wait_s"]


def test_timeouts_and_connection_errors_are_retried():
    s = Script(LLMTransportError("provider request failed", transient=True), OK)
    llm, sleeps = make(s)
    llm.run(REQ)
    assert len(s.calls) == 2 and len(sleeps) == 1


def test_transient_every_time_gives_up_after_configured_count_as_busy():
    s = Script(*[err(503) for _ in range(RETRY["attempts"])])
    llm, sleeps = make(s)
    with pytest.raises(LLMTransportError) as info:
        llm.run(REQ)
    assert len(s.calls) == RETRY["attempts"]
    assert len(sleeps) == RETRY["attempts"] - 1
    assert classify_error(info.value) == "busy"


@pytest.mark.parametrize("status", [401, 403])
def test_bad_key_is_not_retried(status):
    s = Script(err(status))
    llm, sleeps = make(s)
    with pytest.raises(LLMTransportError) as info:
        llm.run(REQ)
    assert len(s.calls) == 1 and sleeps == []
    assert classify_error(info.value) == "bad_key"


@pytest.mark.parametrize("exc", [err(402), err(429, quota=True)])
def test_no_credit_is_not_retried(exc):
    s = Script(exc)
    llm, sleeps = make(s)
    with pytest.raises(LLMTransportError) as info:
        llm.run(REQ)
    assert len(s.calls) == 1 and sleeps == []
    assert classify_error(info.value) == "no_credit"


def test_other_errors_are_generic_and_not_retried():
    s = Script(err(400))
    llm, _ = make(s)
    with pytest.raises(LLMTransportError) as info:
        llm.run(REQ)
    assert len(s.calls) == 1
    assert classify_error(info.value) == "provider_error"
    assert classify_error(ValueError("x")) == "provider_error"
    assert is_transient(err(502)) and not is_transient(err(429, quota=True))


def test_no_fallback_model_is_ever_tried():
    s = Script(*[err(503) for _ in range(RETRY["attempts"])])
    llm, _ = make(s)
    with pytest.raises(LLMTransportError):
        llm.run(REQ)
    assert len(set(s.calls)) == 1 and "main-model" in s.calls[0]
    assert "fallback" not in json.dumps(CFG["llm"])


def test_answering_model_provider_and_prompt_version_are_on_the_result():
    llm, _ = make(Script(OK))
    res = llm.run(REQ)
    assert res.model == "main-model" and res.prompt_version == "obs-test"
    assert res.params["provider"] == "gemini"


def test_metrics_only_makes_zero_transport_calls_retries_included():
    s = Script(err(503), OK)
    llm, sleeps = make(s, metrics_only=True)
    with pytest.raises(MetricsOnlyError):
        llm.run(REQ)
    with pytest.raises(MetricsOnlyError):
        llm.draft_criteria(CRIT)
    assert s.calls == [] and sleeps == []


def test_key_never_in_logs_or_exception_messages(caplog):
    s = Script(*[err(503) for _ in range(RETRY["attempts"])])
    llm, _ = make(s)
    with caplog.at_level(logging.DEBUG), pytest.raises(LLMTransportError) as info:
        llm.run(REQ)
    assert KEY not in str(info.value) and KEY not in repr(llm)
    assert all(KEY not in r.getMessage() for r in caplog.records)
    warns = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warns) == 1 and "reason=busy" in warns[0] and "provider=gemini" in warns[0]


# --------------------------------------------------------------- pipeline run


def make_slots(llm):
    return Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=fakes.FakePose(),
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=llm,
        llm_provider="gemini",
    )


def run_report(tmp_path, slots, **kw):
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    (d / "deck.pdf").write_bytes(b"y")
    inputs = PipelineInputs(
        media_path=str(d / "video.mp4"), pdf_path=str(d / "deck.pdf"), upload_dir=d.parent, **kw
    )
    return run_pipeline("r1", inputs, slots, CFG)


@pytest.mark.parametrize(
    ("outcomes", "key", "calls"),
    [
        ([err(503)] * RETRY["attempts"], "llm_busy", RETRY["attempts"]),
        ([err(401)], "llm_bad_key", 1),
        ([err(429, quota=True)], "llm_no_credit", 1),
    ],
)
def test_failed_llm_never_fails_the_run_and_manifest_names_the_reason(
    tmp_path, outcomes, key, calls
):
    s = Script(*outcomes)
    llm, _ = make(s)
    out = run_report(tmp_path, make_slots(llm))
    lines = out["what_we_did_not_assess"]
    label = CFG["llm"]["providers"]["gemini"]["label"]
    expected = CFG["copy"]["not_assessed"][key].format(provider=label)
    assert out["overall_score"] is None and out["observations"] == []
    assert len(s.calls) == calls
    assert lines.count(expected) == 1
    assert sum("AI-written observations are not available" in x for x in lines) == 1
    assert "{provider}" not in expected and "HTTP" not in expected
    assert KEY not in json.dumps(out)


def test_metrics_only_run_makes_zero_transport_calls(tmp_path):
    s = Script(err(503), OK)
    llm, sleeps = make(s)
    out = run_report(tmp_path, make_slots(llm), metrics_only=True)
    assert s.calls == [] and sleeps == []
    assert CFG["copy"]["not_assessed"]["metrics_only_llm_off"] in out["what_we_did_not_assess"]


def test_resolve_llm_passes_retry_from_config():
    class Store:
        def get_secret(self, provider):
            return KEY

        def selected_provider(self):
            return "gemini"

    llm, _ = pipeline.resolve_llm(CFG, False, store=Store(), transport=Script())
    assert llm.retry["attempts"] == RETRY["attempts"]


# ------------------------------------------------------------- criteria draft


class Failing:
    def __init__(self, exc):
        self.exc = exc

    def draft_criteria(self, request):
        raise self.exc


def post_draft(llm, **body):
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.state.llm_factory = lambda config: llm
    payload = {"goal": "Open with a hook.", **body}
    return TestClient(app).post("/api/criteria/draft", json=payload).json()


@pytest.mark.parametrize(
    ("exc", "reason"),
    [
        (err(503), "busy"),
        (err(429, quota=True), "no_credit"),
        (err(401), "bad_key"),
        (RuntimeError("boom"), "provider_error"),
    ],
)
def test_criteria_draft_returns_specific_reason_and_copy(exc, reason):
    body = post_draft(Failing(exc))
    copy = CFG["criteria"]["unavailable_copy"][reason]
    assert body["available"] is False and body["reason"] == reason
    assert body["message"].startswith(copy.split("{provider}")[0])
    assert "boom" not in body["message"] and "HTTP" not in body["message"]


def test_criteria_draft_retries_transient_then_succeeds():
    s = Script(err(503), OK_CRIT)
    llm, _ = make(s)
    body = post_draft(llm)
    assert body["available"] is True and body["criteria"] == ["Opens with a question"]
    assert len(s.calls) == 2


def test_criteria_draft_metrics_only_calls_nothing():
    s = Script(OK_CRIT)
    llm, _ = make(s)
    body = post_draft(llm, metrics_only=True)
    assert body["reason"] == "metrics_only" and s.calls == []


# ------------------------------------------------- stored result -> report API


def report_client(result):
    from types import SimpleNamespace

    from coach.api import report

    app = FastAPI()
    sessions = {"s1": SimpleNamespace(status="done", result=result)}
    app.state.jobs = SimpleNamespace(get=sessions.get)
    app.include_router(report.router, prefix="/api")
    return TestClient(app)


@pytest.mark.parametrize("fails", [False, True])
def test_report_api_serves_a_finished_run_whether_the_llm_answered_or_failed_busy(tmp_path, fails):
    """The job stores run_pipeline's dict and the API projects it again: both must agree."""
    if fails:
        llm, _ = make(Script(*[err(503) for _ in range(RETRY["attempts"])]))
    else:
        llm, _ = make(Script(OK))
    stored = run_report(tmp_path, make_slots(llm))
    for path in ("/api/report/s1", "/api/session/s1/json"):
        r = report_client(stored).get(path)
        assert r.status_code == 200
        body = r.json()
        assert body["overall_score"] is None
        lines = body["what_we_did_not_assess"]
        label = CFG["llm"]["providers"]["gemini"]["label"]
        busy = CFG["copy"]["not_assessed"]["llm_busy"].format(provider=label)
        assert (busy in lines) is fails
        assert KEY not in json.dumps(body)
