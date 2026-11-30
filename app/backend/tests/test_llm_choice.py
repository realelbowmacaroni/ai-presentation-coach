"""Which provider writes the AI notes (issue 189) and why it can be skipped."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach import pipeline
from coach.api import settings
from coach.api.app import ProviderKeyStore
from coach.config import load_config
from coach.gating import manifest as mf
from coach.settings.keys import KeyStore, KeyStoreError

KEY = "sk-test-SECRET-1234567890abcd"


@pytest.fixture
def cfg():
    return load_config()[0]


@pytest.fixture
def ks(tmp_path):
    return KeyStore(tmp_path / "appdata", use_keyring=False)


@pytest.fixture
def codex_present(monkeypatch):
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: "codex" if name == "codex" else None)


@pytest.fixture
def codex_absent(monkeypatch):
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: None)


def test_default_is_codex_cli_without_keys(cfg, ks, codex_present):
    assert pipeline.choose_llm(cfg, ks) == ("codex_cli", "gpt-5.6-sol", None, None)


def test_chosen_provider_with_key_wins(cfg, ks, codex_present):
    ks.set_key("openai", KEY)
    ks.set_key("gemini", KEY)
    ks.set_llm_provider("gemini")
    provider, model, key, note = pipeline.choose_llm(cfg, ks)
    assert (provider, key, note) == ("gemini", KEY, None)
    assert model == cfg["llm"]["provider_models"]["gemini"]


def test_chosen_provider_without_key_falls_back_to_any_saved_key(cfg, ks, codex_present):
    ks.set_key("anthropic", KEY)
    ks.set_llm_provider("openai")
    provider, model, key, note = pipeline.choose_llm(cfg, ks)
    assert (provider, key, note) == ("anthropic", KEY, None)
    assert model == cfg["llm"]["provider_models"]["anthropic"]


def test_saved_anthropic_key_is_used_without_a_choice(cfg, ks, codex_present):
    # The bug in issue 189: the key landed under anthropic while the default was codex_cli.
    ks.set_key("anthropic", KEY)
    assert pipeline.choose_llm(cfg, ks)[:3] == (
        "anthropic",
        cfg["llm"]["provider_models"]["anthropic"],
        KEY,
    )


def test_codex_choice_ignores_saved_keys_and_keeps_gpt_model(cfg, ks, codex_present):
    ks.set_key("openai", KEY)
    ks.set_llm_provider("codex_cli")
    assert pipeline.choose_llm(cfg, ks) == ("codex_cli", "gpt-5.6-sol", None, None)


def test_note_explains_missing_key_and_cli(cfg, ks, codex_absent):
    note = pipeline.choose_llm(cfg, ks)[3]
    assert "no API key is saved" in note and "Codex CLI was not found" in note
    ks.set_llm_provider("anthropic")
    assert "anthropic" in pipeline.choose_llm(cfg, ks)[3]


def test_default_slots_b2_only_for_illustrator_providers(cfg, ks, codex_present):
    ks.set_key("anthropic", KEY)
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm.provider == "anthropic" and slots.b2 is None
    ks.set_key("openai", KEY)
    ks.set_llm_provider("openai")
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm.provider == "openai" and slots.b2["provider"] == "openai"


def test_default_slots_records_why_there_is_no_ai(cfg, ks, codex_absent):
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm is None and slots.llm_note


def test_metrics_only_builds_no_ai_and_reads_no_key(cfg, codex_present):
    class Boom:
        def __getattr__(self, name):
            raise AssertionError("key store must not be touched in Metrics-Only")

    slots = pipeline.default_slots(cfg, True, key_store=Boom())
    assert slots.llm is None and slots.b2 is None and slots.llm_note is None


def test_manifest_says_why_ai_was_skipped(cfg):
    lines = mf.build_manifest(
        cfg, exclusions=[mf.Exclusion(mf.NO_LLM_KEY, "G", "no API key is saved for openai")]
    )
    assert any("no API key is saved for openai" in line and "Settings" in line for line in lines)
    failed = mf.build_manifest(cfg, exclusions=[mf.Exclusion(mf.ANALYZER_FAILED, "G", "LLMError")])
    assert any("LLMError" in line for line in failed)


def test_keystore_remembers_provider_and_rejects_unknown(ks):
    assert ks.get_llm_provider() is None
    ks.set_llm_provider("codex_cli")
    assert ks.get_llm_provider() == "codex_cli"
    assert ks.ui_status()["llm_provider"] == "codex_cli"
    ks.set_llm_provider(None)
    assert ks.get_llm_provider() is None
    with pytest.raises(KeyStoreError):
        ks.set_llm_provider("asr_api")


def test_provider_key_store_saves_under_the_chosen_provider(ks):
    store = ProviderKeyStore(ks)
    store.set_provider("gemini")
    store.set_key(KEY)
    assert ks.get_secret("gemini") == KEY and ks.get_secret("anthropic") is None
    store.set_provider("codex_cli")
    store.set_key(KEY)  # no key for Codex CLI: nothing stored
    assert store.get_key() is None and ks.providers_set() == ["gemini"]


def test_settings_api_roundtrips_provider(ks):
    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    app.state.key_store = ProviderKeyStore(ks)
    c = TestClient(app)
    r = c.put(
        "/api/settings",
        json={"keep_media_default": False, "metrics_only": False, "llm_provider": "openrouter", "api_key": KEY},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["llm_provider"] == "openrouter" and body["api_key_set"] and KEY not in r.text
    assert ks.get_secret("openrouter") == KEY
    bad = c.put(
        "/api/settings",
        json={"keep_media_default": False, "metrics_only": False, "llm_provider": "nope"},
    )
    assert bad.status_code == 422
