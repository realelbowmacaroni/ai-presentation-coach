import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.api.criteria import router
from coach.config import load_config
from coach.slots import CriteriaDraft
from coach.testing.fakes import FakeLLM

CFG = load_config()[0]
LIMITS = CFG["criteria"]
GOAL_MAX = int(CFG["intake"]["goal_max_chars"])


class RecordingLLM(FakeLLM):
    def __init__(self):
        self.requests = []

    def draft_criteria(self, request):
        self.requests.append(request)
        return super().draft_criteria(request)


def make(llm=None, factory_returns_none=False):
    calls = {"n": 0}

    def factory(config):
        calls["n"] += 1
        return None if factory_returns_none else llm

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.state.llm_factory = factory
    return TestClient(app), calls


def test_draft_happy_path_uses_slot_g_and_config_limits():
    llm = RecordingLLM()
    c, calls = make(llm)
    r = c.post("/api/criteria/draft", json={"goal": "  Open with a hook. Close with a summary.  "})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is True
    assert body["ai_tag"] == LIMITS["ai_tag"] == "AI-assisted, unvalidated"
    assert body["prompt_version"] == "fake-crit-0"
    assert 0 < len(body["criteria"]) <= int(LIMITS["max_items"])
    assert all(len(i) <= int(LIMITS["max_chars_per_item"]) for i in body["criteria"])
    assert calls["n"] == 1
    req = llm.requests[0]
    assert req.goal == "Open with a hook. Close with a summary."
    assert (req.max_items, req.max_chars_per_item) == (
        int(LIMITS["max_items"]),
        int(LIMITS["max_chars_per_item"]),
    )
    assert "score" not in body and "overall_score" not in body


def test_metrics_only_never_touches_factory_or_llm():
    llm = RecordingLLM()
    c, calls = make(llm)
    r = c.post("/api/criteria/draft", json={"goal": "A goal", "metrics_only": True})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False and body["reason"] == "metrics_only"
    assert body["message"] == LIMITS["unavailable_copy"]["metrics_only"] and body["criteria"] == []
    assert body["ai_tag"] == LIMITS["ai_tag"]
    assert calls["n"] == 0 and llm.requests == []


def test_no_llm_is_unavailable():
    c, calls = make(factory_returns_none=True)
    body = c.post("/api/criteria/draft", json={"goal": "A goal"}).json()
    assert body["available"] is False and body["reason"] == "provider_error"
    assert body["criteria"] == [] and calls["n"] == 1


def test_failure_is_unavailable_and_hides_exception_text():
    class Boom(FakeLLM):
        def draft_criteria(self, request):
            raise RuntimeError("secret-provider-detail sk-123")

    c, _ = make(Boom())
    r = c.post("/api/criteria/draft", json={"goal": "A goal"})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "provider_error"
    assert "secret-provider-detail" not in r.text and "sk-123" not in r.text


def test_factory_exception_is_failed_too():
    app = FastAPI()
    app.include_router(router, prefix="/api")

    def factory(config):
        raise RuntimeError("no keyring")

    app.state.llm_factory = factory
    r = TestClient(app).post("/api/criteria/draft", json={"goal": "x"})
    assert r.json()["reason"] == "provider_error" and "keyring" not in r.text


def test_returned_list_is_cleaned_again():
    mx, mc = int(LIMITS["max_items"]), int(LIMITS["max_chars_per_item"])

    class Messy(FakeLLM):
        def draft_criteria(self, request):
            items = ("  ok  ", "", "   ", "x" * (mc + 1)) + tuple(f"c{i}" for i in range(mx + 5))
            return CriteriaDraft(items, "m", "v")

    c, _ = make(Messy())
    body = c.post("/api/criteria/draft", json={"goal": "g"}).json()
    assert body["criteria"][0] == "ok"
    assert len(body["criteria"]) == mx
    assert all(i and len(i) <= mc for i in body["criteria"])


@pytest.mark.parametrize("goal", ["", "   \n ", "x" * (GOAL_MAX + 1)])
def test_empty_or_overlong_goal_is_422_and_factory_not_called(goal):
    c, calls = make(RecordingLLM())
    assert c.post("/api/criteria/draft", json={"goal": goal}).status_code == 422
    assert calls["n"] == 0


def test_goal_at_limit_is_accepted():
    c, _ = make(RecordingLLM())
    r = c.post("/api/criteria/draft", json={"goal": "x" * GOAL_MAX})
    assert r.status_code == 200 and r.json()["available"] is True

def test_saved_metrics_only_setting_blocks_drafting_server_side():
    from types import SimpleNamespace

    llm = RecordingLLM()
    c, calls = make(llm)
    c.app.state.settings_state = SimpleNamespace(metrics_only=True)
    r = c.post("/api/criteria/draft", json={"goal": "A goal", "metrics_only": False})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "metrics_only"
    assert calls["n"] == 0 and llm.requests == []
