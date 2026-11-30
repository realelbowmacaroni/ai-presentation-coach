"""Tests for the first-run model downloader (issue #37). No real weights, no external network."""

from __future__ import annotations

import hashlib
import importlib.util
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import ClassVar

import pytest
import yaml

from coach.models import download as dl
from coach.storage.store import user_data_dir

REPO = Path(__file__).resolve().parents[3]
INSTALLER = REPO / "app" / "packaging" / "models" / "install_models.py"
REAL_MANIFEST = REPO / "app" / "config" / "models.yaml"

ASR_FILES = {"config.json": b'{"a": 1}', "model.bin": bytes(range(256)) * 40}
NC_BYTES = b"abc"


def _git_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


class _Handler(BaseHTTPRequestHandler):
    files: ClassVar[dict[str, bytes]] = {}
    log: ClassVar[list[tuple[str, str | None]]] = []
    ignore_range: ClassVar[bool] = False

    def do_GET(self) -> None:
        data = self.files.get(self.path)
        rng = self.headers.get("Range")
        self.log.append((self.path, rng))
        if data is None:
            self.send_error(404)
            return
        status, body = 200, data
        if rng and not self.ignore_range and rng.startswith("bytes="):
            start = int(rng[6:].split("-")[0])
            status, body = 206, data[start:]
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    _Handler.files = {"/m/" + k: v for k, v in ASR_FILES.items()} | {"/n/x.task": NC_BYTES}
    _Handler.log = []
    _Handler.ignore_range = False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _manifest(tmp_path: Path, base: str, *, corrupt_model_bin: bool = False) -> Path:
    asr = []
    for name, data in ASR_FILES.items():
        e: dict = {"path": name, "url": f"{base}/m/{name}", "size": len(data)}
        if name == "model.bin":
            e["sha256"] = hashlib.sha256(data).hexdigest()
        else:
            e["git_sha1"] = _git_sha1(data)
        asr.append(e)
    if corrupt_model_bin:
        asr[1]["sha256"] = hashlib.sha256(b"something else").hexdigest()
    manifest = {
        "schema_version": 1,
        "models": [
            {
                "id": "fake-asr", "slot": "A+B", "used_for": ["S1"],
                "source": {"type": "url", "origin": base}, "files": asr,
                "license": "MIT", "non_commercial": False, "optional": False,
                "target": "fake-asr",
            },
            {
                "id": "fake-nc", "slot": "D", "used_for": ["B1"],
                "source": {"type": "url", "origin": base},
                "files": [{"path": "x.task", "url": f"{base}/n/x.task", "size": len(NC_BYTES),
                           "md5": hashlib.md5(NC_BYTES, usedforsecurity=False).hexdigest()}],
                "license": "CC-BY-NC-4.0", "non_commercial": True, "optional": True,
                "target": ".",
            },
        ],
    }
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return path


def _yes(plan: dl.DownloadPlan) -> bool:
    return True


# ------------------------------------------------------------ required tests


def test_verifies_hash_and_rejects_corrupt_file(tmp_path: Path, server: str) -> None:
    manifest = _manifest(tmp_path, server, corrupt_model_bin=True)
    models = tmp_path / "models"
    with pytest.raises(dl.DownloadError, match="fake-asr.*hash check"):
        dl.ensure_models(_yes, manifest_path=manifest, models_dir=models)
    target = models / "fake-asr"
    assert not (target / "model.bin").exists()
    assert not (target / "model.bin.part").exists()  # the bad file is deleted, not resumable
    # a good hash on the same bytes verifies
    good = _manifest(tmp_path, server)
    report = dl.ensure_models(_yes, manifest_path=good, models_dir=models)
    assert report.downloaded == ("fake-asr",)
    assert (target / "model.bin").read_bytes() == ASR_FILES["model.bin"]


def test_resume_partial_download(tmp_path: Path, server: str) -> None:
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    target = models / "fake-asr"
    target.mkdir(parents=True)
    data = ASR_FILES["model.bin"]
    (target / "model.bin.part").write_bytes(data[:100])
    seen: list[tuple[str, int, int]] = []
    report = dl.ensure_models(
        _yes, manifest_path=manifest, models_dir=models, progress=lambda *a: seen.append(a)
    )
    assert report.plan.needs_download is False
    assert (target / "model.bin").read_bytes() == data
    assert not (target / "model.bin.part").exists()
    assert ("/m/model.bin", "bytes=100-") in _Handler.log
    labels = {s[0] for s in seen}
    assert "fake-asr/model.bin" in labels
    last = [s for s in seen if s[0] == "fake-asr/model.bin"][-1]
    assert last[1] == last[2] == len(data)


def test_skips_when_already_present(tmp_path: Path, server: str) -> None:
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    dl.ensure_models(_yes, manifest_path=manifest, models_dir=models)
    _Handler.log.clear()

    def no_confirm(plan: dl.DownloadPlan) -> bool:
        raise AssertionError("nothing is missing, so the user must not be asked")

    report = dl.ensure_models(no_confirm, manifest_path=manifest, models_dir=models)
    assert report.downloaded == ()
    assert report.declined is False
    assert _Handler.log == []


# ------------------------------------------------------------------- extras


def test_plan_reports_present_and_missing_without_network(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path, "http://127.0.0.1:9")  # nothing listens; must not be touched
    models = tmp_path / "models"
    (models / "fake-asr").mkdir(parents=True)
    (models / "fake-asr" / "config.json").write_bytes(ASR_FILES["config.json"])
    plan = dl.check_models(manifest, models, include_optional=True)
    by_id = {m.id: m for m in plan.models}
    assert [f.status for f in by_id["fake-asr"].files] == ["ok", "missing"]
    assert by_id["fake-asr"].bytes_to_fetch == len(ASR_FILES["model.bin"])
    assert by_id["fake-nc"].non_commercial is True
    assert by_id["fake-nc"].license == "CC-BY-NC-4.0"
    assert plan.total_bytes == len(ASR_FILES["model.bin"]) + len(NC_BYTES)
    assert [m.id for m in dl.check_models(manifest, models).models] == ["fake-asr"]
    assert [m.id for m in dl.check_models(manifest, models, only=["d"],
                                          include_optional=True).models] == ["fake-nc"]


def test_confirm_false_downloads_nothing(tmp_path: Path, server: str) -> None:
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    asked: list[dl.DownloadPlan] = []

    def decline(plan: dl.DownloadPlan) -> bool:
        asked.append(plan)
        return False

    report = dl.ensure_models(decline, manifest_path=manifest, models_dir=models)
    assert report.declined is True
    assert report.downloaded == ()
    assert len(asked) == 1 and asked[0].total_bytes > 0
    assert _Handler.log == []
    assert not models.exists()


def test_offline_raises_clear_error_with_model_id(tmp_path: Path) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again on exit: connection refused
    manifest = _manifest(tmp_path, f"http://127.0.0.1:{port}")
    with pytest.raises(dl.ModelsOfflineError) as err:
        dl.ensure_models(_yes, manifest_path=manifest, models_dir=tmp_path / "models")
    assert "fake-asr" in str(err.value)
    assert "internet connection" in str(err.value)
    assert "installer script" in str(err.value)


def test_only_and_optional_filters(tmp_path: Path, server: str) -> None:
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    report = dl.ensure_models(_yes, manifest_path=manifest, models_dir=models,
                              only=["D"], include_optional=True)
    assert report.downloaded == ("fake-nc",)
    assert (models / "x.task").read_bytes() == NC_BYTES
    assert not (models / "fake-asr").exists()


def test_download_file_resumes_with_range_header(tmp_path: Path, server: str) -> None:
    data = ASR_FILES["model.bin"]
    part = tmp_path / "f.part"
    part.write_bytes(data[:10])
    dl.download_file(f"{server}/m/model.bin", part, expected_size=len(data))
    assert ("/m/model.bin", "bytes=10-") in _Handler.log
    assert part.read_bytes() == data


def test_download_file_discards_part_longer_than_expected(tmp_path: Path, server: str) -> None:
    data = ASR_FILES["model.bin"]
    part = tmp_path / "f.part"
    part.write_bytes(data + b"extra")
    dl.download_file(f"{server}/m/model.bin", part, expected_size=len(data))
    assert part.read_bytes() == data


def test_server_ignoring_range_restarts_without_doubling(tmp_path: Path, server: str) -> None:
    _Handler.ignore_range = True  # answers 200 with the full body even when Range is sent
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    target = models / "fake-asr"
    target.mkdir(parents=True)
    data = ASR_FILES["model.bin"]
    (target / "model.bin.part").write_bytes(data[:100])
    report = dl.ensure_models(_yes, manifest_path=manifest, models_dir=models)
    assert ("/m/model.bin", "bytes=100-") in _Handler.log  # Range was sent and ignored
    assert report.plan.needs_download is False
    assert (target / "model.bin").read_bytes() == data
    assert dl.verify_file(target / "model.bin", {
        "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}) == "ok"
    assert not (target / "model.bin.part").exists()


def test_body_longer_than_expected_size_is_rejected(tmp_path: Path, server: str) -> None:
    _Handler.files["/m/model.bin"] = ASR_FILES["model.bin"] + b"extra"  # 200, too long
    manifest = _manifest(tmp_path, server)
    models = tmp_path / "models"
    with pytest.raises(dl.DownloadError, match="fake-asr.*size check"):
        dl.ensure_models(_yes, manifest_path=manifest, models_dir=models)
    assert not (models / "fake-asr" / "model.bin").exists()
    assert not (models / "fake-asr" / "model.bin.part").exists()


def test_http_error_is_a_clear_download_error(tmp_path: Path, server: str) -> None:
    with pytest.raises(dl.DownloadError, match="HTTP 404"):
        dl.download_file(f"{server}/nope", tmp_path / "x.part", expected_size=5)
    with pytest.raises(dl.DownloadError, match="http or https"):
        dl.download_file("file:///etc/passwd", tmp_path / "y.part", expected_size=5)


def test_default_models_dir_and_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("COACH_MODELS_DIR", raising=False)
    assert dl.resolve_models_dir() == user_data_dir() / "models"
    monkeypatch.setenv("COACH_MODELS_DIR", str(tmp_path / "env"))
    assert dl.resolve_models_dir() == tmp_path / "env"
    assert dl.resolve_models_dir(tmp_path / "arg") == tmp_path / "arg"


def test_real_manifest_loads_and_plan_lists_every_model(tmp_path: Path) -> None:
    manifest = dl.load_manifest()  # default location, same way coach.config finds its YAML
    assert dl.DEFAULT_MANIFEST == REAL_MANIFEST
    plan = dl.check_models(models_dir=tmp_path, include_optional=True)
    assert {m.id for m in plan.models} == {m["id"] for m in manifest["models"]}
    assert plan.total_bytes == sum(f["size"] for m in manifest["models"] for f in m["files"])
    assert all(m.license for m in plan.models)
    assert any(m.non_commercial for m in plan.models)


def test_bad_manifest_raises_manifest_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema_version: 2\n", encoding="utf-8")
    with pytest.raises(dl.ManifestError, match="schema_version"):
        dl.load_manifest(bad)
    with pytest.raises(dl.ManifestError, match="cannot read manifest"):
        dl.load_manifest(tmp_path / "missing.yaml")


# --------------------------------------------------- parity with the installer


def _load_installer() -> ModuleType:
    spec = importlib.util.spec_from_file_location("install_models_parity", INSTALLER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parity_with_installer_script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    im = _load_installer()
    monkeypatch.delenv("COACH_MODELS_DIR", raising=False)
    assert dl.resolve_models_dir() == im.resolve_models_dir()
    monkeypatch.setenv("COACH_MODELS_DIR", str(tmp_path / "x"))
    assert dl.resolve_models_dir() == im.resolve_models_dir()
    assert dl.MODELS_DIR_ENV == im.MODELS_DIR_ENV
    assert dl.DEFAULT_MANIFEST == im.default_manifest_path()
    blob = tmp_path / "blob.bin"
    blob.write_bytes(b"parity bytes " * 1000)
    for algo in ("sha256", "git_sha1", "md5"):
        assert dl.compute_hash(blob, algo) == im.compute_hash(blob, algo)
    assert dl.compute_hash(blob, "git_sha1") == _git_sha1(blob.read_bytes())
    entry = {"path": "blob.bin", "size": blob.stat().st_size, "sha256": dl.compute_hash(blob, "sha256")}
    assert dl.verify_file(blob, entry) == im.verify_file(blob, entry) == "ok"
