"""Requests from other sites or host names are refused (CSRF and DNS rebinding)."""

from fastapi.testclient import TestClient

from coach.api.app import create_app, request_allowed


def test_request_allowed_rules() -> None:
    assert request_allowed("GET", "127.0.0.1:8123", None, None)
    assert request_allowed("GET", "localhost:5000", None, None)
    assert request_allowed("GET", "[::1]:8123", None, None)
    assert not request_allowed("GET", "evil.example:8123", None, None)
    assert not request_allowed("GET", "", None, None)
    # Writes: no Origin/Referer (non-browser) is fine; loopback origins are fine.
    assert request_allowed("POST", "127.0.0.1:8123", None, None)
    assert request_allowed("POST", "127.0.0.1:8123", "http://127.0.0.1:8123", None)
    assert request_allowed("POST", "127.0.0.1:8000", "http://localhost:3000", None)
    assert request_allowed("POST", "127.0.0.1:8123", None, "http://127.0.0.1:8123/settings/")
    # Cross-site writes are refused.
    assert not request_allowed("POST", "127.0.0.1:8123", "https://evil.example", None)
    assert not request_allowed("POST", "127.0.0.1:8123", None, "https://evil.example/page")
    assert not request_allowed("POST", "127.0.0.1:8123", "null", None)
    assert not request_allowed("DELETE", "127.0.0.1:8123", "http://127.0.0.1.evil.example", None)


def test_foreign_host_header_is_forbidden(tmp_path) -> None:
    client = TestClient(create_app(upload_dir=tmp_path, run_async=False))
    assert client.get("/api/settings").status_code == 200
    r = client.get("/api/settings", headers={"host": "rebind.evil.example:8123"})
    assert r.status_code == 403


def test_cross_site_posts_are_forbidden(tmp_path) -> None:
    client = TestClient(create_app(upload_dir=tmp_path, run_async=False))
    evil = {"origin": "https://evil.example"}
    assert client.post("/api/settings/test-key", headers=evil).status_code == 403
    assert client.post("/api/intake", headers=evil, files={"video": ("a.mp4", b"x")}).status_code == 403
    # Same request without a foreign Origin reaches the route (whatever it answers).
    assert client.post("/api/settings/test-key").status_code != 403
