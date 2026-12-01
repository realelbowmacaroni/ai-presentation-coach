"""Rejected or failed uploads leave no session stuck as queued and no folder behind."""

from fastapi.testclient import TestClient

from coach.api import intake
from coach.api.app import create_app

# No talk_type: it is inferred ("deck" only when a PDF is attached), since a deck talk
# without a PDF is refused before any file is saved (#317).
FORM = {"consent": "1", "setting": "class"}


def _client(tmp_path):
    app = create_app(upload_dir=tmp_path, run_async=False, runner=lambda req, progress: {})
    return app, TestClient(app)


def _no_sessions(app) -> bool:
    return not app.state.jobs._sessions


def test_fake_pdf_is_rejected_and_cleaned(tmp_path) -> None:
    app, client = _client(tmp_path)
    r = client.post("/api/intake", data=FORM,
                    files={"video": ("t.mp4", b"0000", "video/mp4"), "pdf": ("d.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 415
    assert _no_sessions(app)
    assert not any(tmp_path.iterdir())


def test_oversize_upload_is_rejected_and_cleaned(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(intake, "MAX_VIDEO_BYTES", 2)
    app, client = _client(tmp_path)
    r = client.post("/api/intake", data=FORM, files={"video": ("t.mp4", b"too big", "video/mp4")})
    assert r.status_code == 413
    assert _no_sessions(app)
    assert not any(tmp_path.iterdir())


def test_disk_error_is_cleaned(tmp_path, monkeypatch) -> None:
    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(intake, "_save", boom)
    app, client = _client(tmp_path)
    r = client.post("/api/intake", data=FORM, files={"video": ("t.mp4", b"0000", "video/mp4")})
    assert r.status_code == 500
    assert "could not save the upload" in r.text.lower()
    assert _no_sessions(app)
    assert not any(tmp_path.iterdir())
