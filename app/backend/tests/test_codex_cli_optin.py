"""Opt-in Codex CLI provider: hidden unless its environment variable is on, never a fallback."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach import pipeline
from coach.analyzers import llm_byok as byok
from coach.api import criteria, settings
from coach.config import load_config
from coach.settings.keys import KeyStore, KeyStoreError, llm_provider_entries

CFG = load_config()[0]
ENV = CFG["llm"]["cli_providers"]["enabled_env"]
LABEL = CFG["llm"]["cli_providers"]["codex_cli"]["label"]
BASE = {"keep_media_default": False, "metrics_only": False}


class SpyRunner:
    def __init__(self, reply="OK", error=None):
        self.calls = []
        self.reply, self.error = reply, error

    def __call__(self, prompt, model, timeout):
        self.calls.append((prompt, model, timeout))
        if self.error:
            raise self.error
        return self.reply


@pytest.fixture
def store(tmp_path):
    return KeyStore(tmp_path / "data", use_keyring=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(ENV, "1")


@pytest.fixture(autouse=True)
def _off_by_default(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)


def make_client(runner=None, metrics_only=False, factory=None):
    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    app.include_router(criteria.router, prefix="/api")
    app.state.key_store = settings.MemoryKeyStore()
    if runner is not None:
        app.state.cli_runner = runner
    if factory is not None:
        app.state.llm_factory = factory
    c = TestClient(app)
    c.put("/api/settings", json={**BASE, "metrics_only": metrics_only})
    return c


def pick(c, metrics_only=False):
    return c.put(
        "/api/settings", json={**BASE, "metrics_only": metrics_only, "llm_provider": "codex_cli"}
    )


def test_config_default_is_off_and_names_the_variable():
    assert ENV == "COACH_ENABLE_CLI_PROVIDERS"
    assert CFG["llm"]["cli_providers"]["enabled_default"] is False
    assert LABEL == "Codex CLI (testing)"


def test_off_hidden_unselectable_and_refused(store):
    assert "codex_cli" not in [e["id"] for e in llm_provider_entries(CFG)]
    with pytest.raises(KeyStoreError):
        store.set_selected_provider("codex_cli")
    assert pick(make_client()).status_code == 422
    cfg = {**CFG, "llm": {**CFG["llm"], "provider": "codex_cli"}}
    runner = SpyRunner()
    assert pipeline.resolve_llm(cfg, False, store=store, cli_runner=runner) == (
        None,
        "provider_error",
    )
    assert runner.calls == []


def test_on_listed_selectable_and_persisted(on, tmp_path):
    entries = {e["id"]: e for e in llm_provider_entries(CFG)}
    assert entries["codex_cli"]["label"] == LABEL
    assert entries["codex_cli"]["needs_key"] is False
    KeyStore(tmp_path, use_keyring=False).set_selected_provider("codex_cli")
    assert KeyStore(tmp_path, use_keyring=False).selected_provider() == "codex_cli"
    body = pick(make_client()).json()
    assert body["llm_provider"] == "codex_cli" and body["api_key_set"] is False
    assert body["cli_note"]
    assert any(p["id"] == "codex_cli" and p["needs_key"] is False for p in body["llm_providers"])


def test_resolve_llm_needs_no_key_and_uses_the_runner(on, store):
    store.set_selected_provider("codex_cli")
    runner = SpyRunner()
    llm, reason = pipeline.resolve_llm(CFG, False, store=store, cli_runner=runner)
    assert reason is None and llm.provider == "codex_cli"
    assert llm._complete("hi") == "OK" and len(runner.calls) == 1


def test_metrics_only_blocks_without_launching_anything(on, store, monkeypatch):
    store.set_selected_provider("codex_cli")
    spawned = []
    monkeypatch.setattr(byok.subprocess, "run", lambda *a, **k: spawned.append(a))
    runner = SpyRunner()
    assert pipeline.resolve_llm(CFG, True, store=store, cli_runner=runner) == (None, "metrics_only")
    c = make_client(runner=runner)
    pick(c, metrics_only=True)
    assert c.post("/api/settings/test-key").json()["reason"] == "metrics_only"
    assert c.post("/api/criteria/draft", json={"goal": "Teach it"}).json()["reason"] == "metrics_only"
    assert runner.calls == [] and spawned == []


def test_missing_cli_is_a_clean_reason_not_a_hang(on, store, monkeypatch):
    store.set_selected_provider("codex_cli")
    assert pipeline.resolve_llm(CFG, False, store=store, cli_which=lambda _: None) == (
        None,
        "cli_unavailable",
    )
    monkeypatch.setattr(byok.shutil, "which", lambda _: None)
    c = make_client()
    pick(c)
    r = c.post("/api/settings/test-key").json()
    assert r["ok"] is False and r["reason"] == "cli_unavailable"
    assert "not found or not signed in" in r["message"]


def test_test_key_runs_a_tiny_check_through_the_cli(on):
    runner = SpyRunner()
    c = make_client(runner=runner)
    pick(c)
    r = c.post("/api/settings/test-key").json()
    assert r["ok"] is True
    test_key = CFG["llm"]["test_key"]
    assert runner.calls == [(test_key["prompt"], "", float(test_key["cli_timeout_s"]))]


def test_signed_out_failure_is_cli_unavailable(monkeypatch):
    class Done:
        returncode = 1
        stderr = "Not logged in"
        stdout = ""

    monkeypatch.setattr(byok.shutil, "which", lambda _: "codex")
    monkeypatch.setattr(byok.subprocess, "run", lambda *a, **k: Done())
    with pytest.raises(byok.LLMCliUnavailableError) as ei:
        byok._run_codex_cli("hi", "", 5)
    assert byok.classify_error(ei.value) == "cli_unavailable"


def test_checklist_draft_uses_codex_cli_when_selected(on, store):
    store.set_selected_provider("codex_cli")
    reply = json.dumps({"criteria": ["States the goal", "Ends with a summary"]})
    runner = SpyRunner(reply=reply)
    llm, _ = pipeline.resolve_llm(CFG, False, store=store, cli_runner=runner)
    c = make_client(factory=lambda cfg: (llm, None))
    d = c.post("/api/criteria/draft", json={"goal": "Teach it"}).json()
    assert d["available"] is True and d["criteria"] == ["States the goal", "Ends with a summary"]
    assert len(runner.calls) == 1


def test_missing_cli_checklist_message(on, store):
    store.set_selected_provider("codex_cli")
    llm, reason = pipeline.resolve_llm(CFG, False, store=store, cli_which=lambda _: None)
    c = make_client(factory=lambda cfg: (llm, reason))
    d = c.post("/api/criteria/draft", json={"goal": "Teach it"}).json()
    assert d["available"] is False and d["reason"] == "cli_unavailable"


def test_explainer_and_consent_copy_follow_the_selected_provider(on):
    c = make_client()
    assert "Your key is used only for" in c.get("/api/ai").json()["provider_line"]
    pick(c)
    ai = c.get("/api/ai").json()
    assert "key is used only" not in ai["provider_line"] and LABEL in ai["provider_line"]
    assert "OpenAI" in ai["provider_line"]
    assert all("Without a key" not in line for line in ai["lines"])
    assert "codex" in c.get("/api/consent").json()["egress"]


def test_consent_copy_unchanged_when_off():
    assert "codex" not in make_client().get("/api/consent").json()["egress"]
