from fastapi.testclient import TestClient

from coach.api.app import create_app
from coach.settings.keys import KeyStore


def make(tmp_path):
    app = create_app(
        runner=lambda req, p: {},
        upload_dir=tmp_path / "up",
        static_dir=tmp_path / "none",
        key_store=KeyStore(tmp_path / "data", use_keyring=False),
    )
    return TestClient(app)


def test_save_list_rename_delete(tmp_path):
    c = make(tmp_path)
    assert c.get("/api/criteria/templates").json()["templates"] == []
    r = c.post("/api/criteria/templates", json={"name": " Pitch ", "criteria": ["A", " B ", ""]})
    assert r.status_code == 200
    row = r.json()
    assert row["name"] == "Pitch" and row["criteria"] == ["A", "B"]
    body = c.get("/api/criteria/templates").json()
    assert [t["name"] for t in body["templates"]] == ["Pitch"]
    assert body["local_only_note"]
    assert c.patch(f"/api/criteria/templates/{row['id']}", json={"name": "Talk"}).json()["name"] == "Talk"
    assert c.delete(f"/api/criteria/templates/{row['id']}").json() == {"deleted": True}
    assert c.get("/api/criteria/templates").json()["templates"] == []
    assert c.delete(f"/api/criteria/templates/{row['id']}").status_code == 404
    # stored in the per-user data folder, next to settings
    assert (tmp_path / "data" / "rubric_templates.json").exists()


def test_limits_and_duplicates(tmp_path):
    c = make(tmp_path)
    assert c.post("/api/criteria/templates", json={"name": "x", "criteria": []}).status_code == 422
    assert c.post("/api/criteria/templates", json={"name": " ", "criteria": ["a"]}).status_code == 422
    assert c.post("/api/criteria/templates", json={"name": "x" * 500, "criteria": ["a"]}).status_code == 422
    assert c.post("/api/criteria/templates", json={"name": "One", "criteria": ["a"]}).status_code == 200
    assert c.post("/api/criteria/templates", json={"name": "one", "criteria": ["a"]}).status_code == 422
    cfg = c.get("/api/criteria/templates").json()
    for i in range(cfg["max_templates"] - 1):
        assert c.post("/api/criteria/templates", json={"name": f"t{i}", "criteria": ["a"]}).status_code == 200
    over = c.post("/api/criteria/templates", json={"name": "over", "criteria": ["a"]})
    assert over.status_code == 422
