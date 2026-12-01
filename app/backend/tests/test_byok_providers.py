"""Keyed BYOK providers: selection, no fallback, Gemini request shape, manifest lines, API."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from coach import pipeline
from coach.analyzers import illustrators
from coach.analyzers.llm_byok import ByokLLM, LLMTransportError
from coach.api.app import ProviderKeyStore, create_app
from coach.config import load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.settings.keys import KeyStore, KeyStoreError
from coach.slots import CriteriaDraftRequest, LandmarkTrack, PoseSample
from coach.testing import fakes

CFG = load_config()[0]
KEY = "test-key-1234"
OTHER_KEY = "test-key-9999"
GEMINI_MODEL = CFG["llm"]["providers"]["gemini"]["model"]


class SpyTransport:
    def __init__(self, response=None, error=None):
        self.calls = []
        self.response = response
        self.error = error

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body, timeout))
        if self.error:
            raise self.error
        return self.response


def gemini_reply(payload):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}


@pytest.fixture
def store(tmp_path):
    return KeyStore(tmp_path / "data", use_keyring=False)


# ------------------------------------------------------------------ config


def test_config_providers_order_defaults_and_cli_not_selectable():
    llm = CFG["llm"]
    assert llm["provider"] == "gemini"
    assert list(llm["providers"]) == ["gemini", "openai", "anthropic", "openrouter"]
    assert [p["label"] for p in llm["providers"].values()] == [
        "Google Gemini",
        "OpenAI (ChatGPT)",
        "Anthropic (Claude)",
        "OpenRouter",
    ]
    assert llm["providers"]["gemini"]["recommended"] is True
    assert sum(1 for p in llm["providers"].values() if p["recommended"]) == 1
    assert all(p["model"] for p in llm["providers"].values())


# ----------------------------------------------------------------- KeyStore


def test_selected_provider_round_trip_and_validation(store):
    assert store.selected_provider() is None
    store.set_selected_provider("openrouter")
    assert KeyStore(store.dir, use_keyring=False).selected_provider() == "openrouter"
    for bad in ("asr_api", "claude_cli", "codex_cli", "none", ""):
        with pytest.raises(KeyStoreError) as err:
            store.set_selected_provider(bad)
        assert KEY not in str(err.value)
    assert store.selected_provider() == "openrouter"


# ---------------------------------------------------------------- resolve_llm


def test_selected_gemini_with_key_builds_gemini_with_its_model(store):
    store.set_key("gemini", KEY)
    store.set_selected_provider("gemini")
    llm, reason = pipeline.resolve_llm(CFG, False, store=store)
    assert reason is None and isinstance(llm, ByokLLM)
    assert (llm.provider, llm.model) == ("gemini", GEMINI_MODEL)
    assert KEY not in repr(llm)


def test_selection_beats_config_and_uses_that_providers_model(store):
    store.set_key("openai", KEY)
    store.set_selected_provider("openai")
    llm, _ = pipeline.resolve_llm(CFG, False, store=store)
    assert (llm.provider, llm.model) == ("openai", CFG["llm"]["providers"]["openai"]["model"])


def test_config_default_used_when_nothing_selected(store):
    store.set_key("gemini", KEY)
    llm, reason = pipeline.resolve_llm(CFG, False, store=store)
    assert reason is None and llm.provider == "gemini"


def test_key_for_another_provider_is_no_key_without_fallback(store):
    store.set_key("openai", OTHER_KEY)
    store.set_selected_provider("gemini")
    transport = SpyTransport()
    llm, reason = pipeline.resolve_llm(CFG, False, store=store, transport=transport)
    assert (llm, reason) == (None, "no_key")
    assert transport.calls == []
    assert pipeline.build_llm(CFG, False, store=store) is None


def test_no_keys_at_all_is_no_key_never_a_cli(store):
    cfg = {**CFG, "llm": {**CFG["llm"], "provider": "codex_cli"}}
    store.set_selected_provider("gemini")
    assert pipeline.resolve_llm(cfg, False, store=store) == (None, "no_key")


@pytest.mark.parametrize("bad", ["claude_cli", "codex_cli"])
def test_cli_providers_rejected_by_resolve_and_build_llm(store, bad):
    cfg = {**CFG, "llm": {**CFG["llm"], "provider": bad}}
    assert pipeline.resolve_llm(cfg, False, store=store) == (None, "provider_error")
    assert pipeline.build_llm(cfg, False, store=store) is None


def test_metrics_only_returns_none_and_never_calls_transport(store):
    store.set_key("gemini", KEY)
    transport = SpyTransport()
    assert pipeline.resolve_llm(CFG, True, store=store, transport=transport) == (
        None,
        "metrics_only",
    )
    assert transport.calls == []


def test_provider_none_is_provider_off(store):
    cfg = {**CFG, "llm": {**CFG["llm"], "provider": "none"}}
    assert pipeline.resolve_llm(cfg, False, store=store) == (None, "provider_off")


def test_unknown_provider_is_provider_error(store):
    cfg = {**CFG, "llm": {**CFG["llm"], "provider": "mystery"}}
    assert pipeline.resolve_llm(cfg, False, store=store) == (None, "provider_error")


def test_store_failure_is_provider_error_without_details():
    class Broken:
        def selected_provider(self):
            return "gemini"

        def get_secret(self, provider):
            raise RuntimeError("keyring exploded " + KEY)

    llm, reason = pipeline.resolve_llm(CFG, False, store=Broken())
    assert (llm, reason) == (None, "provider_error")


# ------------------------------------------------------------- Gemini shape


def test_gemini_request_shape_and_response_parsing(store):
    store.set_key("gemini", KEY)
    transport = SpyTransport(gemini_reply({"criteria": ["Opens with a question", "Ends with a recap"]}))
    llm, _ = pipeline.resolve_llm(CFG, False, store=store, transport=transport)
    draft = llm.draft_criteria(CriteriaDraftRequest("Open well and close well.", 10, 200))
    assert draft.criteria == ("Opens with a question", "Ends with a recap")
    (url, headers, body, timeout), = transport.calls
    assert url == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent"
    )
    assert headers["x-goog-api-key"] == KEY and "authorization" not in headers
    assert KEY not in url and KEY not in json.dumps(body)
    assert body["contents"][0]["role"] == "user"
    assert body["contents"][0]["parts"][0]["text"]
    gen = body["generationConfig"]
    assert gen["responseMimeType"] == "application/json"
    assert gen["maxOutputTokens"] == CFG["llm"]["max_tokens"]
    assert gen["temperature"] == CFG["llm"]["temperature"]
    assert timeout == CFG["llm"]["timeout_s"]


# --------------------------------------------------------- pipeline manifest


def make_slots(**over):
    base = Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=fakes.FakePose(),
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=fakes.FakeLLM(),
    )
    return replace(base, **over)


def run_report(tmp_path, slots, **kw):
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    (d / "deck.pdf").write_bytes(b"y")
    inputs = PipelineInputs(
        media_path=str(d / "video.mp4"),
        pdf_path=str(d / "deck.pdf"),
        upload_dir=d.parent,
        **kw,
    )
    return run_pipeline("r1", inputs, slots, CFG)


def test_transport_error_gives_failed_line_naming_provider_without_key(store, tmp_path):
    store.set_key("gemini", KEY)
    transport = SpyTransport(error=LLMTransportError("provider returned HTTP 500"))
    llm, _ = pipeline.resolve_llm(CFG, False, store=store, transport=transport)
    out = run_report(tmp_path, make_slots(llm=llm, llm_provider="gemini"))
    lines = out["what_we_did_not_assess"]
    failed = [x for x in lines if "AI-written observations are not available" in x]
    assert len(failed) == 1 and "Google Gemini" in failed[0]
    assert "{provider}" not in failed[0] and "HTTP" not in failed[0]
    assert KEY not in json.dumps(out)
    assert len(transport.calls) == 1


def test_no_key_gives_llm_no_key_line_naming_provider(tmp_path):
    slots = make_slots(llm=None, llm_reason="no_key", llm_provider="gemini")
    out = run_report(tmp_path, slots)
    lines = out["what_we_did_not_assess"]
    expected = CFG["copy"]["not_assessed"]["llm_no_key"].format(provider="Google Gemini")
    assert expected in lines
    assert not any("could not be reached" in x for x in lines)
    assert "Nothing was sent" in expected


def test_build_failure_without_reason_names_provider_label(tmp_path):
    slots = make_slots(llm=None, llm_reason="provider_error", llm_provider="openai")
    lines = run_report(tmp_path, slots)["what_we_did_not_assess"]
    assert any("OpenAI (ChatGPT) could not be reached" in x for x in lines)


def test_metrics_only_keeps_existing_line_and_never_calls_slot(tmp_path):
    class Boom:
        def run(self, request):
            raise AssertionError("called")

    out = run_report(tmp_path, make_slots(llm=Boom()), metrics_only=True)
    lines = out["what_we_did_not_assess"]
    assert CFG["copy"]["not_assessed"]["metrics_only_llm_off"] in lines
    assert not any("{provider}" in x for x in lines)


def test_metrics_only_run_with_real_adapter_makes_zero_transport_calls(tmp_path):
    spy = SpyTransport(response=gemini_reply({"observations": []}))
    llm = ByokLLM.from_config(CFG, KEY, transport=spy, sleep=lambda s: None)
    out = run_report(tmp_path, make_slots(llm=llm, llm_provider="gemini"), metrics_only=True)
    assert spy.calls == []  # no attempt and no retry reached the transport
    assert CFG["copy"]["not_assessed"]["metrics_only_llm_off"] in out["what_we_did_not_assess"]
    assert KEY not in json.dumps(out)


# ------------------------------------------------------------------- API


def api(tmp_path, provider=None):
    ks = ProviderKeyStore(KeyStore(tmp_path / "data", use_keyring=False), provider)
    app = create_app(upload_dir=tmp_path / "up", static_dir=tmp_path / "none", key_store=ks)
    return TestClient(app), ks


def put(c, **body):
    return c.put("/api/settings", json={"keep_media_default": False, "metrics_only": False, **body})


def test_settings_defaults_to_config_provider_with_ordered_list(tmp_path):
    c, _ = api(tmp_path)
    body = c.get("/api/settings").json()
    assert body["llm_provider"] == "gemini"
    assert [p["id"] for p in body["llm_providers"]] == ["gemini", "openai", "anthropic", "openrouter"]
    assert body["llm_providers"][0] == {
        "id": "gemini",
        "label": "Google Gemini",
        "recommended": True,
        "key_set": False,
    }
    assert body["api_key_set"] is False and body["api_key_masked"] is None


def test_settings_provider_then_key_round_trip_per_provider(tmp_path):
    c, ks = api(tmp_path)
    r = put(c, llm_provider="openai", api_key=KEY)
    assert r.status_code == 200 and KEY not in r.text
    body = r.json()
    assert body["llm_provider"] == "openai" and body["api_key_set"] is True
    assert body["api_key_masked"].endswith(KEY[-4:])
    flags = {p["id"]: p["key_set"] for p in body["llm_providers"]}
    assert flags == {"gemini": False, "openai": True, "anthropic": False, "openrouter": False}
    assert ks.backend.get_secret("openai") == KEY and ks.backend.get_secret("anthropic") is None
    # switching shows the other provider's state; the saved key stays with openai
    body = put(c, llm_provider="gemini").json()
    assert body["llm_provider"] == "gemini" and body["api_key_set"] is False
    assert KeyStore(tmp_path / "data", use_keyring=False).selected_provider() == "gemini"
    # clearing applies to the selected provider only
    put(c, llm_provider="openai", api_key="")
    flags = {p["id"]: p["key_set"] for p in c.get("/api/settings").json()["llm_providers"]}
    assert flags["openai"] is False


def test_settings_unknown_provider_is_422_and_changes_nothing(tmp_path):
    c, ks = api(tmp_path)
    for bad in ("asr_api", "claude_cli", "codex_cli", "nope"):
        r = put(c, llm_provider=bad, api_key=KEY)
        assert r.status_code == 422 and KEY not in r.text
    assert ks.backend.selected_provider() is None
    assert not any(ks.backend.get_secret(p) for p in ("gemini", "openai", "anthropic", "openrouter"))


def test_settings_in_memory_store_supports_providers():
    from fastapi import FastAPI

    from coach.api import settings

    app = FastAPI()
    app.include_router(settings.router, prefix="/api")
    c = TestClient(app)
    assert c.get("/api/settings").json()["llm_provider"] == "gemini"
    body = put(c, llm_provider="anthropic", api_key=KEY).json()
    assert body["llm_provider"] == "anthropic" and body["api_key_set"] is True
    assert {p["id"]: p["key_set"] for p in body["llm_providers"]}["anthropic"] is True
    assert put(c, llm_provider="bad").status_code == 422
    assert KEY not in c.get("/api/settings").text


def test_ai_copy_shape_comes_from_config(tmp_path):
    c, _ = api(tmp_path)
    body = c.get("/api/ai").json()
    ai = CFG["copy"]["ai"]
    assert body["title"] == "What the AI does" == ai["title"]
    assert body["lines"] == ai["lines"] and len(body["lines"]) == 3
    assert (body["provider"], body["provider_label"]) == ("gemini", "Google Gemini")
    assert body["provider_line"] == "Your key is used only for Google Gemini."
    assert body["key_set"] is False
    put(c, llm_provider="openrouter", api_key=KEY)
    body = c.get("/api/ai").json()
    assert body["provider_line"] == "Your key is used only for OpenRouter."
    assert body["key_set"] is True and KEY not in json.dumps(body)
    text = " ".join(body["lines"])
    assert "AI-written, unvalidated" in text and "Never a score" in text
    for banned in ("good", "bad", "poor", "improve"):
        assert banned not in text.lower()


def test_consent_maps_to_camel_case(tmp_path):
    c, _ = api(tmp_path)
    body = c.get("/api/consent").json()
    consent = CFG["copy"]["consent"]
    assert set(body) == {
        "version",
        "title",
        "acknowledge",
        "egress",
        "metricsOnlyLabel",
        "metricsOnlyDetail",
        "autoDelete",
        "bans",
        "noClaims",
    }
    assert body["metricsOnlyLabel"] == consent["metrics_only_label"]
    assert body["autoDelete"] == consent["auto_delete"]
    assert body["noClaims"] == consent["no_claims"]
    assert body["bans"] == consent["bans"] and body["version"] == "consent-v1"


# ------------------------------------------------------------- criteria


COPY = CFG["criteria"]["unavailable_copy"]


def test_criteria_no_key_names_selected_provider_and_sends_nothing(tmp_path):
    c, _ = api(tmp_path)
    put(c, llm_provider="openai")
    body = c.post("/api/criteria/draft", json={"goal": "Open with a hook."}).json()
    assert body["available"] is False and body["reason"] == "no_key"
    assert body["message"] == COPY["no_key"].format(provider="OpenAI (ChatGPT)")


def test_criteria_provider_error_when_transport_fails(tmp_path):
    c, ks = api(tmp_path)
    ks.backend.set_key("gemini", KEY)
    transport = SpyTransport(error=LLMTransportError("provider returned HTTP 403"))
    c.app.state.llm_factory = lambda cfg: pipeline.resolve_llm(
        cfg, False, store=ks.backend, transport=transport
    )
    r = c.post("/api/criteria/draft", json={"goal": "Open with a hook."})
    body = r.json()
    assert body["reason"] == "provider_error" and len(transport.calls) == 1
    assert body["message"] == COPY["provider_error"].format(provider="Google Gemini")
    assert KEY not in r.text and "403" not in r.text


def test_criteria_provider_off_and_metrics_only_messages(tmp_path):
    c, _ = api(tmp_path)
    c.app.state.llm_factory = lambda cfg: (None, "provider_off")
    body = c.post("/api/criteria/draft", json={"goal": "x"}).json()
    assert body["reason"] == "provider_off" and body["message"] == COPY["provider_off"]
    body = c.post("/api/criteria/draft", json={"goal": "x", "metrics_only": True}).json()
    assert body["reason"] == "metrics_only" and body["message"] == COPY["metrics_only"]
    assert set(COPY) == {
        "metrics_only",
        "no_key",
        "provider_error",
        "provider_off",
        "busy",
        "no_credit",
        "bad_key",
    }


def test_criteria_default_route_resolves_through_the_apps_key_store(tmp_path):
    c, ks = api(tmp_path)
    ks.backend.set_key("gemini", KEY)
    ks.backend.set_selected_provider("gemini")
    seen = {}

    def fake_resolve(config, metrics_only, *, store=None, transport=None):
        seen["store"] = store
        return None, "no_key"

    original = pipeline.resolve_llm
    pipeline.resolve_llm = fake_resolve
    try:
        body = c.post("/api/criteria/draft", json={"goal": "x"}).json()
    finally:
        pipeline.resolve_llm = original
    assert body["reason"] == "no_key" and seen["store"] is ks.backend


def test_fake_key_never_in_any_response(tmp_path):
    c, _ = api(tmp_path)
    put(c, llm_provider="gemini", api_key=KEY)
    texts = [
        c.get("/api/settings").text,
        c.get("/api/ai").text,
        c.get("/api/consent").text,
        c.post("/api/criteria/draft", json={"goal": "x", "metrics_only": True}).text,
    ]
    assert all(KEY not in t for t in texts)


# -------------------------------------------------------- B2 vision gating


class MovingPose:
    """Wrists move so B1 emits non-zero energy and B2 would run if supported."""

    def track(self, frames):
        samples = tuple(
            PoseSample(
                t=f.t,
                person_detected=True,
                left_wrist=(0.3 + 0.2 * (f.index % 2), 0.5),
                right_wrist=(0.7, 0.5 - 0.2 * (f.index % 2)),
                shoulder_width=0.4,
            )
            for f in frames
        )
        return LandmarkTrack(samples=samples, framing_ok=True)


@pytest.mark.parametrize("provider", ["anthropic", "openrouter"])
def test_default_slots_leaves_b2_none_for_non_vision_provider(store, provider):
    store.set_key(provider, KEY)
    store.set_selected_provider(provider)
    slots = pipeline.default_slots(CFG, False, key_store=store)
    assert slots.llm is not None and slots.llm_provider == provider
    assert slots.b2 is None


@pytest.mark.parametrize("provider", ["gemini", "openai"])
def test_default_slots_populates_b2_for_vision_provider_with_key(store, provider):
    store.set_key(provider, KEY)
    store.set_selected_provider(provider)
    slots = pipeline.default_slots(CFG, False, key_store=store)
    assert slots.b2 == {
        "provider": provider,
        "model": CFG["llm"]["providers"][provider]["model"],
        "key": KEY,
    }
    mo_slots = pipeline.default_slots(CFG, True, key_store=store)
    assert mo_slots.llm is None and mo_slots.b2 is None


@pytest.mark.parametrize(
    ("provider", "label"),
    [("anthropic", "Anthropic (Claude)"), ("openrouter", "OpenRouter")],
)
def test_b2_non_vision_provider_skipped_with_manifest_line_and_zero_calls(
    tmp_path, monkeypatch, provider, label
):
    calls = []

    def fail_b2(*a, **kw):
        calls.append((a, kw))
        raise AssertionError("B2 must not be called for a non-vision provider")

    monkeypatch.setattr(illustrators, "VideoFrameSource", fail_b2)
    monkeypatch.setattr(illustrators, "IllustratorClassifier", fail_b2)

    cfg = {**CFG, "plugins": {**CFG["plugins"], "B2": True}}
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    (d / "deck.pdf").write_bytes(b"y")
    inputs = PipelineInputs(
        media_path=str(d / "video.mp4"),
        pdf_path=str(d / "deck.pdf"),
        upload_dir=d.parent,
        keep_media=True,
    )
    slots = make_slots(pose=MovingPose(), b2=None, llm_provider=provider)
    out = run_pipeline("r1", inputs, slots, cfg)
    assert calls == []
    metrics = {e["metric"] for e in out["events"]}
    assert "B1" in metrics and "B2" not in metrics
    expected = CFG["copy"]["not_assessed"]["b2_no_vision_adapter"].format(
        metric="B2", provider=label
    )
    assert expected in out["what_we_did_not_assess"]
    assert out["overall_score"] is None

    # Same run in Metrics-Only skips B2 with zero calls and omits b2_no_vision_adapter.
    mo_out = run_pipeline("r2", replace(inputs, metrics_only=True), slots, cfg)
    assert calls == []
    assert "B2" not in {e["metric"] for e in mo_out["events"]}
    assert expected not in mo_out["what_we_did_not_assess"]
    assert not any("vision adapter" in line for line in mo_out["what_we_did_not_assess"])
    assert CFG["copy"]["not_assessed"]["metrics_only_llm_off"] in mo_out["what_we_did_not_assess"]
    assert mo_out["overall_score"] is None
