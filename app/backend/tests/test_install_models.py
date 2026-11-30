"""Tests for the AI model installer (issue #86). No real weights, no external network."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import ClassVar

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "app" / "packaging" / "models" / "install_models.py"
MANIFEST = REPO / "app" / "config" / "models.yaml"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("install_models", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


im = _load()


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _fake_manifest(tmp_path: Path, files: dict[str, bytes], *, sha_for: tuple[str, ...] = ()) -> Path:
    """A small manifest with one required model (slot A+B) and one optional model (slot D)."""
    entries = []
    for name, data in files.items():
        e: dict = {"path": name, "url": f"https://example.invalid/m/{name}", "size": len(data)}
        if name in sha_for:
            e["sha256"] = hashlib.sha256(data).hexdigest()
        else:
            e["git_sha1"] = _git_blob_sha1(data)
        entries.append(e)
    manifest = {
        "schema_version": 1,
        "models_dir": {"env_override": "COACH_MODELS_DIR"},
        "models": [
            {
                "id": "fake-asr", "slot": "A+B", "used_for": ["S1"],
                "source": {"type": "url", "origin": "https://example.invalid/m"},
                "files": entries, "license": "MIT", "non_commercial": False,
                "optional": False, "target": "fake-asr",
            },
            {
                "id": "fake-nc", "slot": "D", "used_for": ["B1"],
                "source": {"type": "url", "origin": "https://example.invalid/n"},
                "files": [{"path": "x.task", "url": "https://example.invalid/n/x.task", "size": 3,
                           "md5": hashlib.md5(b"abc").hexdigest()}],
                "license": "CC-BY-NC-4.0", "non_commercial": True, "optional": True, "target": ".",
            },
        ],
    }
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return path


# ---------------------------------------------------------------- manifest


def test_manifest_schema_valid() -> None:
    data = im.load_manifest(MANIFEST)
    assert data["schema_version"] == 1
    assert data["models_dir"]["env_override"] == "COACH_MODELS_DIR"
    ids = {m["id"] for m in data["models"]}
    assert {"faster-whisper-large-v3-turbo", "crisperwhisper-v1"} <= ids
    for m in data["models"]:
        for field in ("id", "slot", "used_for", "source", "files", "license", "non_commercial", "optional", "target"):
            assert field in m, (m["id"], field)
        assert m["license"]
        if m["source"]["type"] == "huggingface":
            assert re.fullmatch(r"[0-9a-f]{40}", m["source"]["revision"]), m["id"]
        for f in m["files"]:
            assert f["size"] > 0
            assert f["url"].startswith("https://")
            algo, digest = im.file_hash_entry(f)
            assert len(digest) == {"sha256": 64, "git_sha1": 40, "md5": 32}[algo]
            if m["source"]["type"] == "huggingface":
                assert f["url"].count(m["source"]["revision"]) == 1  # pinned URL
    crisper = next(m for m in data["models"] if m["id"] == "crisperwhisper-v1")
    assert crisper["license"] == "CC-BY-NC-4.0"
    assert crisper["non_commercial"] is True
    assert crisper["source"]["repo"] == "nyrahealth/CrisperWhisper"
    # The gesture analyzer expects these exact names directly in the models dir.
    mp_files = {f["path"] for m in data["models"] if m["slot"] == "D" for f in m["files"]}
    assert mp_files == {
        "pose_landmarker_lite.task",
        "hand_landmarker.task",
        "face_landmarker.task",
    }
    assert all(m["target"] == "." for m in data["models"] if m["slot"] == "D")


def test_manifest_has_no_local_paths() -> None:
    text = MANIFEST.read_text(encoding="utf-8") + SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z]:\\\\?[A-Za-z]", text.replace("%LOCALAPPDATA%", ""))


def test_invalid_manifest_rejected(tmp_path: Path) -> None:
    bad = _fake_manifest(tmp_path, {"a.bin": b"x"})
    data = yaml.safe_load(bad.read_text(encoding="utf-8"))
    data["models"][0]["files"][0]["git_sha1"] = "abc"
    with pytest.raises(im.ManifestError):
        im.validate_manifest(data)
    data["models"][0]["files"][0]["path"] = "../escape"
    with pytest.raises(im.ManifestError):
        im.validate_manifest(data)


# ---------------------------------------------------------------- verify


def test_verify_rejects_bad_hash(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = b"hello model"
    manifest = _fake_manifest(tmp_path, {"a.bin": good})
    models_dir = tmp_path / "models"
    target = models_dir / "fake-asr"
    target.mkdir(parents=True)
    (target / "a.bin").write_bytes(good)
    (models_dir / "x.task").write_bytes(b"abc")
    base = ["--manifest", str(manifest), "--models-dir", str(models_dir), "--verify"]
    assert im.main(base) == im.EXIT_OK
    # Same size, different bytes: the hash check must catch it.
    (target / "a.bin").write_bytes(b"HELLO model")
    assert im.main(base) == im.EXIT_VERIFY_FAILED
    assert "HASH" in capsys.readouterr().out
    # Missing file is also a failure.
    (target / "a.bin").unlink()
    assert im.main(base) == im.EXIT_VERIFY_FAILED
    assert "MISSING" in capsys.readouterr().out


def test_offline_check_requires_required_models_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = b"payload"
    manifest = _fake_manifest(tmp_path, {"a.bin": good})
    models_dir = tmp_path / "models"
    args = ["--manifest", str(manifest), "--models-dir", str(models_dir), "--offline-check"]
    assert im.main(args) == im.EXIT_VERIFY_FAILED
    assert "fake-asr/a.bin" in capsys.readouterr().out
    (models_dir / "fake-asr").mkdir(parents=True)
    (models_dir / "fake-asr" / "a.bin").write_bytes(good)
    assert im.main(args) == im.EXIT_OK  # the optional model is not needed


def test_all_hash_kinds_verify(tmp_path: Path) -> None:
    data = b"abc"
    f = tmp_path / "f.bin"
    f.write_bytes(data)
    assert im.verify_file(f, {"size": 3, "sha256": hashlib.sha256(data).hexdigest()}) == "ok"
    assert im.verify_file(f, {"size": 3, "md5": hashlib.md5(data).hexdigest()}) == "ok"
    assert im.verify_file(f, {"size": 3, "git_sha1": _git_blob_sha1(data)}) == "ok"
    assert im.verify_file(f, {"size": 4, "sha256": hashlib.sha256(data).hexdigest()}) == "size"


# ---------------------------------------------------------------- list / only


def test_list_shows_license_and_size(capsys: pytest.CaptureFixture[str]) -> None:
    assert im.main(["--manifest", str(MANIFEST), "--list"]) == im.EXIT_OK
    out = capsys.readouterr().out
    assert "CC-BY-NC-4.0" in out
    assert "MIT" in out
    assert "crisperwhisper-v1" in out
    assert re.search(r"\d+\.\d (MB|GB)", out)
    assert "YES" in out  # the non-commercial flag
    assert "Total:" in out


def test_only_slot_filters(capsys: pytest.CaptureFixture[str]) -> None:
    assert im.main(["--manifest", str(MANIFEST), "--list", "--only", "D"]) == im.EXIT_OK
    out = capsys.readouterr().out
    assert "mediapipe-pose-landmarker-lite" in out
    assert "crisperwhisper-v1" not in out
    assert im.main(["--manifest", str(MANIFEST), "--list", "--only", "d,a+b"]) == im.EXIT_OK
    both = capsys.readouterr().out
    assert "crisperwhisper-v1" in both and "mediapipe-hand-landmarker" in both
    assert im.main(["--manifest", str(MANIFEST), "--list", "--only", "Z"]) == im.EXIT_USAGE


def test_models_dir_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("COACH_MODELS_DIR", str(tmp_path / "env"))
    assert im.resolve_models_dir() == tmp_path / "env"
    assert im.resolve_models_dir(tmp_path / "arg") == tmp_path / "arg"
    monkeypatch.delenv("COACH_MODELS_DIR")
    assert im.resolve_models_dir().parts[-2:] == ("ai-presentation-coach", "models")


# ---------------------------------------------------------------- download


class _RangeHandler(BaseHTTPRequestHandler):
    root: Path
    requests: ClassVar[list[str | None]] = []

    def do_GET(self) -> None:
        name = self.path.rsplit("/", 1)[-1]
        f = self.root / name
        if not f.is_file():
            self.send_error(404)
            return
        data = f.read_bytes()
        rng = self.headers.get("Range")
        type(self).requests.append(rng)
        if rng and (m := re.fullmatch(r"bytes=(\d+)-", rng)):
            start = int(m.group(1))
            body = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            body = data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server(tmp_path: Path):
    root = tmp_path / "served"
    root.mkdir()
    handler = type("H", (_RangeHandler,), {"root": root, "requests": []})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(handler))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield root, f"http://127.0.0.1:{httpd.server_address[1]}", handler
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=5)


def test_download_and_resume(tmp_path: Path, server, capsys: pytest.CaptureFixture[str]) -> None:
    root, base, handler = server
    payload = bytes(range(256)) * 40
    (root / "a.bin").write_bytes(payload)
    (root / "b.json").write_bytes(b'{"k": 1}')
    manifest = _fake_manifest(tmp_path, {"a.bin": payload, "b.json": b'{"k": 1}'}, sha_for=("a.bin",))
    models_dir = tmp_path / "models"
    # A half-finished download from an earlier run.
    part = models_dir / "fake-asr" / "a.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(payload[:1000])
    args = ["--manifest", str(manifest), "--models-dir", str(models_dir), "--base-url", base, "--yes"]
    assert im.main(args) == im.EXIT_OK
    assert (models_dir / "fake-asr" / "a.bin").read_bytes() == payload
    assert (models_dir / "fake-asr" / "b.json").read_bytes() == b'{"k": 1}'
    assert not list(models_dir.rglob("*.part"))
    assert "bytes=1000-" in handler.requests  # it resumed with a Range header
    assert not (models_dir / "x.task").exists()  # optional model skipped
    # Second run downloads nothing.
    handler.requests.clear()
    assert im.main(args) == im.EXIT_OK
    assert handler.requests == []
    assert "already installed" in capsys.readouterr().out


def test_download_bad_hash_not_installed(tmp_path: Path, server) -> None:
    root, base, _ = server
    (root / "a.bin").write_bytes(b"WRONG BYTES")
    manifest = _fake_manifest(tmp_path, {"a.bin": b"right bytes"})
    models_dir = tmp_path / "models"
    code = im.main(["--manifest", str(manifest), "--models-dir", str(models_dir), "--base-url", base, "--yes"])
    assert code == im.EXIT_DOWNLOAD_FAILED
    assert not (models_dir / "fake-asr" / "a.bin").exists()
    assert not (models_dir / "fake-asr" / "a.bin.part").exists()


def test_prompt_declined_downloads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = _fake_manifest(tmp_path, {"a.bin": b"data"})
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    code = im.main(["--manifest", str(manifest), "--models-dir", str(tmp_path / "m"), "--with-optional"])
    out = capsys.readouterr().out
    assert code == im.EXIT_DECLINED
    assert "non-commercial" in out.lower()  # the optional NC model is flagged before asking
    assert not (tmp_path / "m").exists()


def test_apply_base_url() -> None:
    assert im.apply_base_url("https://h.example/a/b.bin?x=1", "http://127.0.0.1:9") == "http://127.0.0.1:9/a/b.bin?x=1"
    assert im.apply_base_url("https://h.example/a", None) == "https://h.example/a"


def test_default_models_dir_matches_backend_data_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    from coach.storage.store import user_data_dir

    monkeypatch.delenv("COACH_MODELS_DIR", raising=False)
    assert im.default_models_dir() == user_data_dir() / "models"
    assert im.resolve_models_dir() == user_data_dir() / "models"
