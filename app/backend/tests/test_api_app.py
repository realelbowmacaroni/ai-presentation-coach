from fastapi.testclient import TestClient

from coach.api.app import ProviderKeyStore, create_app
from coach.settings.keys import KeyStore


def test_app_registers_report_and_settings(tmp_path):
    store = ProviderKeyStore(KeyStore(tmp_path, use_keyring=False), "anthropic")
    c = TestClient(create_app(upload_dir=tmp_path / "up", static_dir=tmp_path / "none", key_store=store))
    assert c.get("/api/report/missing").status_code == 404
    body = {"keep_media_default": False, "metrics_only": False, "api_key": "sk-test-abcdef123456"}
    got = c.put("/api/settings", json=body).json()
    assert got["api_key_set"] is True and got["api_key_masked"].endswith("3456")
    assert KeyStore(tmp_path, use_keyring=False).get_secret("anthropic") == body["api_key"]


def test_analyzer_registry_resolves():
    from coach.analyzers import EVENT_BUILDERS, REGISTRY, load

    assert all(callable(load(n)) for n in (*REGISTRY, *EVENT_BUILDERS))

def test_app_registers_criteria_draft_and_respects_saved_metrics_only(tmp_path):
    store = ProviderKeyStore(KeyStore(tmp_path, use_keyring=False), "anthropic")
    app = create_app(upload_dir=tmp_path / "up", static_dir=tmp_path / "none", key_store=store)
    calls = []
    app.state.llm_factory = lambda cfg: calls.append(cfg)  # would be Slot G; must stay unused
    c = TestClient(app)
    c.put("/api/settings", json={"keep_media_default": False, "metrics_only": True})
    r = c.post("/api/criteria/draft", json={"goal": "Open with a question."})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "metrics_only"
    assert calls == []


def test_static_export_rsc_prefetch_path_is_served(tmp_path):
    site = tmp_path / "out"
    (site / "settings" / "__next.settings").mkdir(parents=True)
    (site / "settings" / "__next.settings" / "__PAGE__.txt").write_text("rsc")
    (site / "settings" / "index.html").write_text("<html></html>")
    c = TestClient(create_app(upload_dir=tmp_path / "up", static_dir=site))
    assert c.get("/settings/__next.settings.__PAGE__.txt").text == "rsc"
    assert c.get("/settings/__next.settings/__PAGE__.txt").text == "rsc"
    assert c.get("/settings/__next.nope.__PAGE__.txt").status_code == 404
    assert c.get("/settings/").status_code == 200
