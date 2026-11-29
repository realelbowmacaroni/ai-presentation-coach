"""First-run model downloader (issue #37), the in-app counterpart of the installer script (#86).

Reads the model manifest (``app/config/models.yaml``), works out what is already on disk and
verified, and, only after the caller's ``confirm`` callback says yes, downloads what is missing
into the per-user models folder. Downloads stream to a ``.part`` file, resume with HTTP Range,
are hash-checked, and only then renamed into place. A finished file that does not match its
hash is deleted.

This module contacts model hosts only (never a BYOK/LLM provider), and only after the user
confirms. It never prints: the UI or CLI renders the returned data and the raised errors.
Standard library plus ``pyyaml``.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from coach.analyzers.gesture import MODELS_DIR_ENV
from coach.storage.store import user_data_dir

SUPPORTED_SCHEMA_VERSION = 1
CHUNK = 1024 * 1024
HASH_KEYS = ("sha256", "git_sha1", "md5")
HASH_LENGTHS = {"sha256": 64, "git_sha1": 40, "md5": 32}
REQUIRED_MODEL_FIELDS = (
    "id", "slot", "used_for", "source", "files", "license", "non_commercial", "optional", "target",
)
REQUIRED_FILE_FIELDS = ("path", "url", "size")
HEX_RE = re.compile(r"^[0-9a-f]+$")
# Same approach as coach.config.DEFAULT_PATH: relative to this file, up to ``app/``.
DEFAULT_MANIFEST = Path(__file__).resolve().parents[4] / "config" / "models.yaml"


class ModelsError(RuntimeError):
    """Base class for every error raised by this module."""


class ManifestError(ModelsError, ValueError):
    """The manifest is missing, unreadable or invalid."""


class DownloadError(ModelsError):
    """A download failed or the downloaded file did not match its hash."""


class ModelsOfflineError(DownloadError):
    """The model host could not be reached."""


# ------------------------------------------------------------------ manifest


def _safe_relative(value: Any, what: str) -> None:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"{what} must be a non-empty string")
    p = Path(value)
    if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", value):
        raise ManifestError(f"{what} must be a relative path without '..': {value!r}")


def file_hash_entry(entry: dict[str, Any]) -> tuple[str, str]:
    """Return ``(algorithm, hex digest)`` for a file entry, sha256 preferred."""
    for key in HASH_KEYS:
        if entry.get(key):
            return key, str(entry[key]).lower()
    raise ManifestError(f"file {entry.get('path')!r} has no hash ({', '.join(HASH_KEYS)})")


def _validate_model(m: Any, seen: set[str]) -> None:
    if not isinstance(m, dict):
        raise ManifestError("every model must be a mapping")
    for field in REQUIRED_MODEL_FIELDS:
        if field not in m:
            raise ManifestError(f"model {m.get('id')!r} is missing {field!r}")
    mid = m["id"]
    if mid in seen:
        raise ManifestError(f"duplicate model id {mid!r}")
    seen.add(mid)
    if not m["license"]:
        raise ManifestError(f"model {mid!r} has no license")
    if not isinstance(m["non_commercial"], bool) or not isinstance(m["optional"], bool):
        raise ManifestError(f"model {mid!r}: non_commercial and optional must be booleans")
    _safe_relative(m["target"], f"model {mid!r} target")
    if not isinstance(m["files"], list) or not m["files"]:
        raise ManifestError(f"model {mid!r}: files must be a non-empty list")
    for f in m["files"]:
        for field in REQUIRED_FILE_FIELDS:
            if not isinstance(f, dict) or field not in f:
                raise ManifestError(f"model {mid!r}: file entry is missing {field!r}")
        _safe_relative(f["path"], f"model {mid!r} file path")
        if not isinstance(f["size"], int) or f["size"] < 0:
            raise ManifestError(f"model {mid!r} file {f['path']!r}: size must be an integer")
        algo, digest = file_hash_entry(f)
        if len(digest) != HASH_LENGTHS[algo] or not HEX_RE.match(digest):
            raise ManifestError(f"model {mid!r} file {f['path']!r}: bad {algo} value")


def validate_manifest(data: Any) -> dict[str, Any]:
    """Check the manifest shape (the fields this module reads); return it unchanged."""
    if not isinstance(data, dict):
        raise ManifestError("manifest must be a mapping")
    if data.get("schema_version") != SUPPORTED_SCHEMA_VERSION:
        raise ManifestError(f"unsupported schema_version {data.get('schema_version')!r}")
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise ManifestError("models must be a non-empty list")
    seen: set[str] = set()
    for m in models:
        _validate_model(m, seen)
    return data


def load_manifest(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load and validate the manifest (default: ``app/config/models.yaml``)."""
    p = Path(path) if path else DEFAULT_MANIFEST
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ManifestError(f"cannot read manifest {p.name}: {exc}") from exc
    return validate_manifest(data)


# --------------------------------------------------------------- locations


def default_models_dir() -> Path:
    """``<user data dir>/models`` (Windows: under LOCALAPPDATA)."""
    return user_data_dir() / "models"


def resolve_models_dir(arg: str | os.PathLike[str] | None = None) -> Path:
    """Explicit argument first, then ``COACH_MODELS_DIR``, then the per-user default."""
    chosen = arg or os.environ.get(MODELS_DIR_ENV)
    return Path(chosen) if chosen else default_models_dir()


# --------------------------------------------------------------- hashing


def compute_hash(path: Path, algo: str) -> str:
    """Hex digest of ``path``. ``git_sha1`` is the Git blob id (``blob <size>\\0`` prefix)."""
    if algo == "git_sha1":
        h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode(), usedforsecurity=False)
    elif algo == "md5":
        h = hashlib.md5(usedforsecurity=False)
    else:
        h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def verify_file(path: Path, entry: dict[str, Any]) -> str:
    """Return ``"ok"``, ``"missing"``, ``"size"`` or ``"hash"``. No network."""
    if not path.is_file():
        return "missing"
    if path.stat().st_size != entry["size"]:
        return "size"
    algo, digest = file_hash_entry(entry)
    return "ok" if compute_hash(path, algo) == digest else "hash"


# ------------------------------------------------------------------- plan


@dataclass(frozen=True)
class FilePlan:
    """One manifest file: where it goes and whether it is already there and verified."""

    path: str
    url: str
    size: int
    dest: Path
    status: str  # "ok", "missing", "size" or "hash"

    @property
    def needs_download(self) -> bool:
        return self.status != "ok"


@dataclass(frozen=True)
class ModelPlan:
    """One model with its license and the state of each file."""

    id: str
    slot: str
    used_for: tuple[str, ...]
    license: str
    non_commercial: bool
    optional: bool
    files: tuple[FilePlan, ...]

    @property
    def present(self) -> bool:
        """True when every file is on disk and verified."""
        return not any(f.needs_download for f in self.files)

    @property
    def bytes_to_fetch(self) -> int:
        return sum(f.size for f in self.files if f.needs_download)


@dataclass(frozen=True)
class DownloadPlan:
    """What is present and what is missing. Built without any network access."""

    models_dir: Path
    models: tuple[ModelPlan, ...]

    @property
    def pending(self) -> tuple[ModelPlan, ...]:
        """Models that still have files to download."""
        return tuple(m for m in self.models if not m.present)

    @property
    def present(self) -> tuple[ModelPlan, ...]:
        return tuple(m for m in self.models if m.present)

    @property
    def total_bytes(self) -> int:
        """Total bytes that would be downloaded."""
        return sum(m.bytes_to_fetch for m in self.models)

    @property
    def needs_download(self) -> bool:
        return bool(self.pending)


@dataclass(frozen=True)
class DownloadReport:
    """Outcome of :func:`ensure_models`."""

    plan: DownloadPlan  # re-checked after downloading
    declined: bool
    downloaded: tuple[str, ...]  # model ids fetched in this call


def _select(
    manifest: dict[str, Any], only: Sequence[str] | None, include_optional: bool
) -> list[dict[str, Any]]:
    wanted = {s.strip().lower() for chunk in (only or []) for s in chunk.split(",") if s.strip()}
    out = []
    for m in manifest["models"]:
        if wanted and str(m["slot"]).lower() not in wanted:
            continue
        if m["optional"] and not include_optional:
            continue
        out.append(m)
    return out


def check_models(
    manifest_path: str | os.PathLike[str] | None = None,
    models_dir: str | os.PathLike[str] | None = None,
    *,
    only: Sequence[str] | None = None,
    include_optional: bool = False,
) -> DownloadPlan:
    """Report, per model, what is present and verified and what is missing. No network.

    ``only`` filters by slot (``"A+B"``, ``"D"``; case-insensitive). Optional models are left
    out unless ``include_optional`` is set.
    """
    manifest = load_manifest(manifest_path)
    base = resolve_models_dir(models_dir)
    models = []
    for m in _select(manifest, only, include_optional):
        files = []
        for f in m["files"]:
            dest = base / m["target"] / f["path"]
            files.append(FilePlan(
                path=f["path"], url=f["url"], size=int(f["size"]), dest=dest,
                status=verify_file(dest, f),
            ))
        models.append(ModelPlan(
            id=m["id"], slot=str(m["slot"]), used_for=tuple(str(u) for u in m["used_for"]),
            license=str(m["license"]), non_commercial=m["non_commercial"],
            optional=m["optional"], files=tuple(files),
        ))
    return DownloadPlan(models_dir=base, models=tuple(models))


# --------------------------------------------------------------- download


def download_file(
    url: str,
    part: Path,
    *,
    expected_size: int,
    progress: Callable[[int, int], None] | None = None,
    timeout: float = 60.0,
) -> None:
    """Stream ``url`` into ``part``, resuming with HTTP Range if ``part`` already exists.

    The caller verifies the hash and renames ``part`` into place. ``progress`` receives
    ``(bytes done, expected size)``. Raises :class:`ModelsOfflineError` when the host cannot
    be reached and :class:`DownloadError` for HTTP errors.
    """
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise DownloadError("model URLs must use http or https")
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > expected_size:
        part.unlink()
        have = 0
    if have >= expected_size and expected_size != 0:
        return  # already complete; the caller verifies it
    headers = {"User-Agent": "ai-presentation-coach-model-downloader"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            if have and resp.status != 206:
                have = 0  # server ignored Range: start over
            with part.open("ab" if have else "wb") as out:
                done = have
                while chunk := resp.read(CHUNK):
                    out.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, expected_size)
    except urllib.error.HTTPError as exc:
        raise DownloadError(f"HTTP {exc.code} for {urllib.parse.urlsplit(url).path}") from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise ModelsOfflineError(f"cannot reach the model host: {exc}") from exc


def _fetch(
    f: FilePlan, entry: dict[str, Any], on_bytes: Callable[[int, int], None] | None
) -> None:
    part = f.dest.with_name(f.dest.name + ".part")
    download_file(f.url, part, expected_size=f.size, progress=on_bytes)
    status = verify_file(part, entry)
    if status != "ok":
        part.unlink(missing_ok=True)  # a bad partial must not be resumed
        raise DownloadError(f"{f.path}: downloaded file failed the {status} check and was deleted")
    os.replace(part, f.dest)


def _iter_pending(plan: DownloadPlan) -> Iterator[tuple[ModelPlan, FilePlan]]:
    for m in plan.pending:
        for f in m.files:
            if f.needs_download:
                yield m, f


def ensure_models(
    confirm: Callable[[DownloadPlan], bool],
    *,
    manifest_path: str | os.PathLike[str] | None = None,
    models_dir: str | os.PathLike[str] | None = None,
    only: Sequence[str] | None = None,
    include_optional: bool = False,
    progress: Callable[[str, int, int], None] | None = None,
) -> DownloadReport:
    """Make sure the selected models are on disk, downloading only what is missing.

    ``confirm`` is required and is called with the :class:`DownloadPlan` (sizes, licenses,
    ``non_commercial``) before any download starts; if it returns False nothing is downloaded
    and the report has ``declined=True``. It is not called when nothing is missing.
    ``progress(label, bytes_done, total)`` is called per file, label ``"<model id>/<path>"``.

    Raises :class:`ModelsOfflineError` (names the model) when the host cannot be reached, and
    :class:`DownloadError` for HTTP errors or a file that fails its hash (it is deleted).
    """
    manifest = load_manifest(manifest_path)
    entries = {(m["id"], f["path"]): f for m in manifest["models"] for f in m["files"]}
    plan = check_models(manifest_path, models_dir, only=only, include_optional=include_optional)
    if not plan.needs_download:
        return DownloadReport(plan, declined=False, downloaded=())
    if not confirm(plan):
        return DownloadReport(plan, declined=True, downloaded=())
    fetched: list[str] = []
    for model, f in _iter_pending(plan):
        label = f"{model.id}/{f.path}"

        def on_bytes(done: int, total: int, _label: str = label) -> None:
            if progress:
                progress(_label, done, total)

        try:
            _fetch(f, entries[(model.id, f.path)], on_bytes)
        except ModelsOfflineError as exc:
            raise ModelsOfflineError(
                f"Could not download model {model.id!r} ({f.path}): {exc}. The app needs an "
                "internet connection once to fetch its models. Connect and try again, or run "
                "the model installer script."
            ) from exc
        except DownloadError as exc:
            raise DownloadError(f"Model {model.id!r}: {exc}") from exc
        if model.id not in fetched:
            fetched.append(model.id)
    final = check_models(manifest_path, models_dir, only=only, include_optional=include_optional)
    return DownloadReport(final, declined=False, downloaded=tuple(fetched))
