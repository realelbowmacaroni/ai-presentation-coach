"""Fixes from the second review (#317): form flags, deck without PDF, Metrics-Only that
survives a restart, keep-media default, Host parsing, early upload size limit, Windows
alternate paths and concurrent settings writes."""

from __future__ import annotations

import threading

import pytest
from fastapi.testclient import TestClient

from coach.api import intake
from coach.api.app import BodyLimit, ProviderKeyStore, _host_name, create_app
from coach.settings.keys import KeyStore

VIDEO = {"video": ("t.mp4", b"0000", "video/mp4")}


def _app(tmp_path, store_dir=None, **kw):
    jobs: list[intake.JobRequest] = []

    def runner(req, progress):
        jobs.append(req)
        return {}

    store = ProviderKeyStore(KeyStore(store_dir or tmp_path / "data", use_keyring=False))
    app = create_app(upload_dir=tmp_path / "up", run_async=False, runner=runner, key_store=store, **kw)
    return app, TestClient(app), jobs


# ---------------------------------------------------------------- form flags


@pytest.mark.parametrize("value", ["", "0", "false", "no", "off", "False"])
def test_consent_must_be_an_explicit_yes(tmp_path, value) -> None:
    _, client, jobs = _app(tmp_path)
    r = client.post("/api/intake", data={"consent": value}, files=VIDEO)
    assert r.status_code == 400
    assert jobs == []


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", "TRUE"])
def test_consent_yes_values(tmp_path, value) -> None:
    _, client, jobs = _app(tmp_path)
    assert client.post("/api/intake", data={"consent": value}, files=VIDEO).status_code == 200
    assert len(jobs) == 1


@pytest.mark.parametrize(("value", "kept"), [("0", False), ("false", False), ("no", False), ("1", True)])
def test_keep_media_reads_only_an_explicit_yes(tmp_path, value, kept) -> None:
    _, client, jobs = _app(tmp_path)
    client.post("/api/intake", data={"consent": "1", "keep_media": value}, files=VIDEO)
    assert jobs[0].keep_media is kept


def test_metrics_only_form_flag_false_is_off(tmp_path) -> None:
    _, client, jobs = _app(tmp_path)
    client.post("/api/intake", data={"consent": "1", "metrics_only": "false"}, files=VIDEO)
    assert jobs[0].metrics_only is False


# ------------------------------------------------------ keep-media default


def _settings(client, **over):
    body = {"keep_media_default": False, "metrics_only": False, **over}
    r = client.put("/api/settings", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_keep_media_falls_back_to_the_saved_default(tmp_path) -> None:
    _, client, jobs = _app(tmp_path)
    _settings(client, keep_media_default=True)
    client.post("/api/intake", data={"consent": "1"}, files=VIDEO)
    assert jobs[0].keep_media is True


def test_explicit_keep_media_no_overrides_the_saved_default(tmp_path) -> None:
    _, client, jobs = _app(tmp_path)
    _settings(client, keep_media_default=True)
    client.post("/api/intake", data={"consent": "1", "keep_media": "0"}, files=VIDEO)
    assert jobs[0].keep_media is False


def test_keep_media_default_is_off(tmp_path) -> None:
    _, client, jobs = _app(tmp_path)
    client.post("/api/intake", data={"consent": "1"}, files=VIDEO)
    assert jobs[0].keep_media is False


# ------------------------------------------------------- deck without PDF


def test_deck_talk_without_pdf_is_refused(tmp_path) -> None:
    app, client, jobs = _app(tmp_path)
    r = client.post("/api/intake", data={"consent": "1", "talk_type": "deck"}, files=VIDEO)
    assert r.status_code == 422
    assert "pdf" in r.json()["detail"].lower()
    assert jobs == [] and not app.state.jobs._sessions


# --------------------------------------------- Metrics-Only survives restart


def test_metrics_only_from_settings_survives_a_restart(tmp_path) -> None:
    data = tmp_path / "data"
    _, client, _ = _app(tmp_path, data)
    _settings(client, metrics_only=True)

    _, client2, jobs = _app(tmp_path, data)  # a new app = the app restarted
    assert client2.get("/api/settings").json()["metrics_only"] is True
    client2.post("/api/intake", data={"consent": "1"}, files=VIDEO)
    assert jobs[0].metrics_only is True


def test_metrics_only_blocks_the_draft_after_a_restart(tmp_path) -> None:
    data = tmp_path / "data"
    _, client, _ = _app(tmp_path, data)
    _settings(client, metrics_only=True)

    app2, client2, _ = _app(tmp_path, data)
    app2.state.llm_factory = lambda config: pytest.fail("no AI call in Metrics-Only")
    r = client2.post("/api/criteria/draft", json={"goal": "Explain the method"})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "metrics_only"


def test_metrics_only_from_consent_is_saved(tmp_path) -> None:
    data = tmp_path / "data"
    _, client, _ = _app(tmp_path, data)
    assert client.post("/api/consent", json={"version": "v", "metrics_only": True}).status_code == 200
    assert KeyStore(data, use_keyring=False).metrics_only_toggle() is True


def test_turning_metrics_only_off_is_saved(tmp_path) -> None:
    data = tmp_path / "data"
    _, client, _ = _app(tmp_path, data)
    _settings(client, metrics_only=True)
    _settings(client, metrics_only=False)
    _, client2, _ = _app(tmp_path, data)
    assert client2.get("/api/settings").json()["metrics_only"] is False


# ------------------------------------------------------------- Host parsing


@pytest.mark.parametrize(
    ("header", "host"),
    [
        ("localhost:8000", "localhost"),
        ("127.0.0.1", "127.0.0.1"),
        ("[::1]:8000", "::1"),
        ("LOCALHOST:1", "localhost"),
        ("localhost:8000@evil.example", ""),
        ("evil.example@localhost:8000", ""),
        ("localhost:abc", ""),
        ("localhost:80:81", ""),
        ("localhost/x", ""),
        ("[::1", ""),
        ("[::1]x", ""),
        ("", ""),
    ],
)
def test_host_name_parsing(header, host) -> None:
    assert _host_name(header) == host


def test_malformed_host_is_refused(tmp_path) -> None:
    _, client, _ = _app(tmp_path)
    r = client.get("/api/settings", headers={"host": "localhost:8000@evil.example"})
    assert r.status_code == 403


# ------------------------------------------------------- early size limit


def test_upload_over_the_limit_is_refused_from_content_length(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(intake, "MAX_INTAKE_BODY_BYTES", 100)
    app, client, jobs = _app(tmp_path)
    r = client.post("/api/intake", data={"consent": "1"}, files={"video": ("t.mp4", b"x" * 500, "video/mp4")})
    assert r.status_code == 413
    assert jobs == [] and not app.state.jobs._sessions


def _drive(app, chunks, headers=()):
    """Run an ASGI app on a POST whose body arrives in ``chunks``; return (status, body)."""
    import asyncio

    messages = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]
    sent: list[dict] = []

    async def receive():
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/up", "headers": list(headers)}
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], body


async def _reader(scope, receive, send):
    """A route that reads the whole body, then answers 200."""
    while True:
        message = await receive()
        if not message.get("more_body"):
            break
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def test_body_limit_stops_a_stream_without_content_length() -> None:
    status, body = _drive(BodyLimit(_reader, {"/up": 10}), [b"x" * 6, b"x" * 6, b"x" * 6])
    assert status == 413 and b"too large" in body.lower()


def test_body_limit_lets_a_small_stream_through() -> None:
    status, body = _drive(BodyLimit(_reader, {"/up": 10}), [b"x" * 4, b"x" * 4])
    assert (status, body) == (200, b"ok")


def test_body_limit_refuses_a_malformed_content_length() -> None:
    status, _ = _drive(BodyLimit(_reader, {"/up": 10}), [b"x"], headers=[(b"content-length", b"lots")])
    assert status == 413


def test_body_limit_ignores_other_paths() -> None:
    status, _ = _drive(BodyLimit(_reader, {"/other": 1}), [b"x" * 50])
    assert status == 200


# --------------------------------------------- Windows alternate path forms


def test_colon_paths_are_not_served(tmp_path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<p>home</p>", encoding="utf-8")
    _, client, _ = _app(tmp_path, static_dir=site)
    assert client.get("/index.html").status_code == 200
    assert client.get("/index.html::$DATA").status_code == 404
    assert client.get("/index.html:stream").status_code == 404


# -------------------------------------------------- concurrent settings writes


def test_concurrent_settings_writes_keep_every_change(tmp_path) -> None:
    errors: list[BaseException] = []
    stores = [KeyStore(tmp_path, use_keyring=False) for _ in range(2)]

    def provider_writer() -> None:
        try:
            for _ in range(40):
                stores[0].set_selected_provider("openai")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def metrics_writer() -> None:
        try:
            for i in range(40):
                stores[1].set_metrics_only(i % 2 == 0)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=provider_writer), threading.Thread(target=metrics_writer)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    check = KeyStore(tmp_path, use_keyring=False)
    assert check.selected_provider() == "openai"
    assert check.metrics_only_toggle() is False  # the last write (i = 39) was False
    assert not [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]  # no temp file left behind
