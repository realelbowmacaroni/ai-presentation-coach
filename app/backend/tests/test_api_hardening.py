"""Local-server hardening (#274): loopback-only Host/Origin, intake cleanup, quiet logs.
Synthetic data and fakes only; nothing is networked."""

import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from coach.analyzers import llm_byok
from coach.api import intake as intake_mod
from coach.api.app import LOOPBACK_HOSTS, _host_name, create_app

PDF = b"%PDF-1.4\n%fake\n"
FORM = {"consent": "1", "setting": "class"}


def make(tmp_path, base_url="http://127.0.0.1", allowed_hosts=LOOPBACK_HOSTS):
    calls = []

    def fake(req, progress):
        calls.append(req)
        return {"session_id": req.session_id}

    app = create_app(
        runner=fake,
        upload_dir=tmp_path / "up",
        static_dir=tmp_path / "none",
        run_async=False,
        allowed_hosts=allowed_hosts,
    )
    return TestClient(app, base_url=base_url), app, calls


def post_intake(c, headers=None, files=None):
    files = files or {"video": ("talk.mp4", b"vid", "video/mp4")}
    return c.post("/api/intake", data=FORM, files=files, headers=headers or {})


# ---- Host


@pytest.mark.parametrize(
    "base_url",
    ["http://127.0.0.1", "http://127.0.0.1:8000", "http://localhost", "http://localhost:3000"],
)
def test_loopback_hosts_are_served(tmp_path, base_url):
    c, _, _ = make(tmp_path, base_url=base_url)
    assert c.get("/api/sessions").status_code == 200


def test_host_header_forms_are_parsed():
    # The TestClient cannot carry a bracketed IPv6 port, so the parser is checked directly.
    for raw in ("[::1]", "[::1]:8000", "127.0.0.1:3000", "LOCALHOST:8000", "localhost"):
        assert _host_name(raw) in LOOPBACK_HOSTS, raw
    for raw in ("evil.example:8000", "127.0.0.1.evil.example", "", "[::2]:1"):
        assert _host_name(raw) not in LOOPBACK_HOSTS, raw


@pytest.mark.parametrize(
    "base_url", ["http://evil.example", "http://evil.example:8000", "http://127.0.0.1.evil.example"]
)
def test_outside_host_is_refused(tmp_path, base_url):
    c, _, _ = make(tmp_path, base_url=base_url)
    r = c.get("/api/sessions")
    assert r.status_code == 403 and "detail" in r.json()


def test_testclient_host_is_refused_when_strict_and_served_by_factory_default(tmp_path):
    strict, _, _ = make(tmp_path, base_url="http://testserver")
    assert strict.get("/api/sessions").status_code == 403
    default = TestClient(create_app(upload_dir=tmp_path / "up", static_dir=tmp_path / "none"))
    assert default.get("/api/sessions").status_code == 200


# ---- Origin


def test_cross_site_post_is_refused_and_nothing_runs(tmp_path):
    c, _, calls = make(tmp_path)
    for origin in ("https://evil.example", "http://127.0.0.1.evil.example", "null"):
        assert post_intake(c, headers={"Origin": origin}).status_code == 403, origin
    assert calls == [] and not (tmp_path / "up").exists()
    r = c.post("/api/settings/test-key", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize(
    "origin", ["http://localhost:3000", "http://127.0.0.1:8000", "http://[::1]:3000"]
)
def test_loopback_origin_post_is_allowed(tmp_path, origin):
    c, _, calls = make(tmp_path)
    assert post_intake(c, headers={"Origin": origin}).status_code == 200
    assert len(calls) == 1


def test_post_without_origin_is_allowed(tmp_path):
    c, _, _ = make(tmp_path)
    assert post_intake(c).status_code == 200


def test_foreign_origin_on_a_read_is_not_blocked_by_the_origin_rule(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.get("/api/sessions", headers={"Origin": "https://evil.example"}).status_code == 200


# ---- intake cleanup on every save failure


def assert_clean(app, tmp_path):
    assert app.state.jobs._sessions == {}
    up = tmp_path / "up"
    assert not up.exists() or list(up.iterdir()) == []


def test_too_large_video_drops_session_and_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(intake_mod, "MAX_VIDEO_BYTES", 2)
    c, app, calls = make(tmp_path)
    assert post_intake(c).status_code == 413
    assert_clean(app, tmp_path)
    assert calls == []


def test_too_large_pdf_drops_session_and_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(intake_mod, "MAX_PDF_BYTES", 2)
    c, app, _ = make(tmp_path)
    files = {"video": ("t.mp4", b"v", "video/mp4"), "pdf": ("d.pdf", PDF, "application/pdf")}
    assert post_intake(c, files=files).status_code == 413
    assert_clean(app, tmp_path)


def test_pdf_signature_failure_drops_session_and_folder(tmp_path):
    c, app, _ = make(tmp_path)
    files = {
        "video": ("t.mp4", b"v", "video/mp4"),
        "pdf": ("d.pdf", b"not a pdf", "application/pdf"),
    }
    assert post_intake(c, files=files).status_code == 415
    assert_clean(app, tmp_path)


def test_unsupported_type_creates_no_session(tmp_path):
    c, app, _ = make(tmp_path)
    assert post_intake(c, files={"video": ("t.exe", b"v", "x/y")}).status_code == 415
    assert_clean(app, tmp_path)


def test_disk_error_drops_session_and_folder(tmp_path, monkeypatch):
    def boom(upload, dest, limit):
        dest.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(intake_mod, "_save", boom)
    c, app, _ = make(tmp_path)
    r = post_intake(c)
    assert r.status_code == 500 and "disk" not in r.text
    assert_clean(app, tmp_path)


def test_folder_creation_error_drops_session(tmp_path, monkeypatch):
    def boom(self, *a, **k):
        raise OSError("read-only")

    monkeypatch.setattr(intake_mod.Path, "mkdir", boom)
    c, app, _ = make(tmp_path)
    assert post_intake(c).status_code == 500
    assert app.state.jobs._sessions == {}


# ---- quiet logs


def test_codex_failure_logs_exit_code_only(monkeypatch, caplog):
    secret = "TRANSCRIPT-TEXT-SHOULD-NOT-LEAK"
    monkeypatch.setattr(llm_byok.shutil, "which", lambda name: "codex")
    monkeypatch.setattr(
        llm_byok.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=3, stderr=secret, stdout=""),
    )
    with caplog.at_level(logging.DEBUG), pytest.raises(llm_byok.LLMTransportError):
        llm_byok._run_codex_cli("prompt", "m", 5.0)
    assert "3" in caplog.text and secret not in caplog.text


def test_job_failure_logs_exception_type_only(tmp_path, caplog):
    secret = "TRANSCRIPT-TEXT-SHOULD-NOT-LEAK"

    def runner(req, progress):
        raise ValueError(secret)

    app = create_app(
        runner=runner, upload_dir=tmp_path / "up", static_dir=tmp_path / "none", run_async=False
    )
    c = TestClient(app, base_url="http://127.0.0.1")
    with caplog.at_level(logging.DEBUG):
        r = post_intake(c)
    sid = r.json()["session_id"]
    assert c.get(f"/api/session/{sid}/status").json()["error"] == "ValueError"
    assert "ValueError" in caplog.text and secret not in caplog.text
