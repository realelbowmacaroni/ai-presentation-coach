"""Which provider writes the AI notes and why it can be skipped (dev-phase-1 provider model)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach import pipeline
from coach.analyzers.slide_sync import AutoTimeSync
from coach.api import settings
from coach.api.app import ProviderKeyStore
from coach.config import load_config
from coach.gating import manifest as mf
from coach.settings.keys import KeyStore

KEY = "sk-test-SECRET-1234567890abcd"


@pytest.fixture
def cfg():
    return load_config()[0]


@pytest.fixture
def ks(tmp_path):
    return KeyStore(tmp_path / "appdata", use_keyring=False)


def test_default_slots_b2_wired_for_illustrator_providers(cfg, ks):
    ks.set_key("gemini", KEY)
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm.provider == "gemini" and slots.b2["provider"] == "gemini"
    assert slots.b2["key"] == KEY
    assert slots.b2["model"] == cfg["llm"]["providers"]["gemini"]["model"]
    ks.set_key("anthropic", KEY)
    ks.set_selected_provider("anthropic")
    assert pipeline.default_slots(cfg, False, key_store=ks).b2 is None
    ks.set_key("openai", KEY)
    ks.set_selected_provider("openai")
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm.provider == "openai" and slots.b2["provider"] == "openai"


def test_default_slots_records_why_there_is_no_ai(cfg, ks):
    slots = pipeline.default_slots(cfg, False, key_store=ks)
    assert slots.llm is None and slots.llm_reason == "no_key" and slots.b2 is None
    assert slots.llm_provider == cfg["llm"]["provider"]


def test_metrics_only_builds_no_ai_and_reads_no_key(cfg):
    class Boom:
        def __getattr__(self, name):
            raise AssertionError("key store must not be touched in Metrics-Only")

    slots = pipeline.default_slots(cfg, True, key_store=Boom())
    assert slots.llm is None and slots.b2 is None and slots.llm_reason == "metrics_only"


def test_default_slots_builds_automatic_slide_sync(cfg, ks):
    # D2 must not be silently skipped: the E2 slot is the automatic syncer.
    slots = pipeline.default_slots(cfg, True, key_store=ks)
    assert isinstance(slots.sync, AutoTimeSync)


def test_manifest_says_why_ai_was_skipped(cfg):
    lines = mf.build_manifest(
        cfg, exclusions=[mf.Exclusion(mf.LLM_NO_KEY, "G", None, "Google Gemini")]
    )
    assert any("no API key is saved for Google Gemini" in line for line in lines)
    failed = mf.build_manifest(cfg, exclusions=[mf.Exclusion(mf.ANALYZER_FAILED, "G", "LLMError")])
    assert any("AI-written observations are not available" in line for line in failed)


def test_provider_key_store_saves_under_the_selected_provider(ks):
    store = ProviderKeyStore(ks)
    store.set_selected_provider("gemini")
    store.set_key(KEY)
    assert ks.get_secret("gemini") == KEY and ks.get_secret("anthropic") is None
    assert store.get_key() == KEY and store.key_set("gemini") and not store.key_set("openai")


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
