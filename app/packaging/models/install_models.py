#!/usr/bin/env python3
"""AI model installer (issue #86).

Reads the model manifest (``app/config/models.yaml``), shows what will be
downloaded, asks first, downloads into the per-user models folder, checks every
file's hash, and only then moves it into place. No weights live in the repo.

Standalone: Python 3.12 standard library plus ``pyyaml``.

Exit codes:
    0  success (everything asked for is installed and verified)
    1  verify or offline check failed (a file is missing or does not match)
    2  usage or manifest error (bad flag, unreadable or invalid manifest)
    3  download failed (network error or hash mismatch after download)
    4  the user declined the download prompt
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import yaml

EXIT_OK = 0
EXIT_VERIFY_FAILED = 1
EXIT_USAGE = 2
EXIT_DOWNLOAD_FAILED = 3
EXIT_DECLINED = 4

MODELS_DIR_ENV = "COACH_MODELS_DIR"
APP_DIR_NAME = "ai-presentation-coach"  # same folder as coach.storage.store.user_data_dir()
SUPPORTED_SCHEMA_VERSION = 1
CHUNK = 1024 * 1024
HASH_KEYS = ("sha256", "git_sha1", "md5")
HASH_LENGTHS = {"sha256": 64, "git_sha1": 40, "md5": 32}
REQUIRED_MODEL_FIELDS = (
    "id", "slot", "used_for", "source", "files", "license", "non_commercial", "optional", "target",
)
REQUIRED_FILE_FIELDS = ("path", "url", "size")
HEX_RE = re.compile(r"^[0-9a-f]+$")


class ManifestError(ValueError):
    """The manifest is missing, unreadable or invalid."""


class DownloadError(RuntimeError):
    """A download failed or the downloaded file did not match its hash."""


# ------------------------------------------------------------------ manifest


def default_manifest_path() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "config" / "models.yaml"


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


def validate_manifest(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ManifestError("manifest must be a mapping")
    if data.get("schema_version") != SUPPORTED_SCHEMA_VERSION:
        raise ManifestError(f"unsupported schema_version {data.get('schema_version')!r}")
    if not isinstance(data.get("models_dir"), dict):
        raise ManifestError("models_dir description is missing")
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise ManifestError("models must be a non-empty list")
    seen: set[str] = set()
    for m in models:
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
        if not isinstance(m["used_for"], list) or not m["used_for"]:
            raise ManifestError(f"model {mid!r}: used_for must be a non-empty list")
        _safe_relative(m["target"], f"model {mid!r} target")
        src = m["source"]
        if not isinstance(src, dict):
            raise ManifestError(f"model {mid!r}: source must be a mapping")
        if src.get("type") == "huggingface":
            rev = str(src.get("revision", ""))
            if not (len(rev) == 40 and HEX_RE.match(rev)) or not src.get("repo"):
                raise ManifestError(f"model {mid!r}: needs repo and a 40-hex revision")
        elif src.get("type") == "url":
            if not src.get("origin"):
                raise ManifestError(f"model {mid!r}: url source needs an origin")
        else:
            raise ManifestError(f"model {mid!r}: unknown source type {src.get('type')!r}")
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
    return data


def load_manifest(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load and validate the manifest (default: ``app/config/models.yaml``)."""
    p = Path(path) if path else default_manifest_path()
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ManifestError(f"cannot read manifest {p.name}: {exc}") from exc
    return validate_manifest(data)


def select_models(
    manifest: dict[str, Any], only: Sequence[str] | None = None, *, with_optional: bool = True
) -> list[dict[str, Any]]:
    """Models whose slot is in ``only`` (case-insensitive; entries may be comma lists)."""
    wanted = {s.strip().lower() for chunk in (only or []) for s in chunk.split(",") if s.strip()}
    out = []
    for m in manifest["models"]:
        if wanted and str(m["slot"]).lower() not in wanted:
            continue
        if m["optional"] and not with_optional:
            continue
        out.append(m)
    return out


# --------------------------------------------------------------- locations


def default_models_dir() -> Path:
    """Per-user models folder. Windows: LOCALAPPDATA; elsewhere an XDG data dir."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_DIR_NAME / "models"


def resolve_models_dir(arg: str | os.PathLike[str] | None = None) -> Path:
    """``--models-dir`` first, then ``COACH_MODELS_DIR``, then the OS default."""
    chosen = arg or os.environ.get(MODELS_DIR_ENV)
    return Path(chosen) if chosen else default_models_dir()


def file_path(models_dir: Path, model: dict[str, Any], entry: dict[str, Any]) -> Path:
    return models_dir / model["target"] / entry["path"]


def apply_base_url(url: str, base_url: str | None) -> str:
    """Swap the scheme and host of ``url`` for ``base_url`` (used by tests and mirrors)."""
    if not base_url:
        return url
    src = urllib.parse.urlsplit(url)
    base = urllib.parse.urlsplit(base_url)
    path = base.path.rstrip("/") + src.path
    return urllib.parse.urlunsplit((base.scheme, base.netloc, path, src.query, ""))


# --------------------------------------------------------------- hashing


def compute_hash(path: Path, algo: str) -> str:
    if algo == "git_sha1":
        h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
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


# --------------------------------------------------------------- download


def download_file(
    url: str,
    part: Path,
    *,
    expected_size: int,
    progress: Callable[[int, int], None] | None = None,
    timeout: float = 60.0,
) -> None:
    """Stream ``url`` into the ``part`` file, resuming with HTTP Range if it already exists.

    This is the one place that touches the network. The first-run downloader (#37,
    ``coach.models.download``) can replace this function; the caller verifies the hash
    afterwards and only then renames ``part`` into place.
    """
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > expected_size:
        part.unlink()
        have = 0
    if have < expected_size or expected_size == 0:
        headers = {"User-Agent": "ai-presentation-coach-model-installer"}
        if have:
            headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if have and resp.status != 206:
                    have = 0  # server ignored Range: start over
                mode = "ab" if have else "wb"
                with part.open(mode) as out:
                    done = have
                    while chunk := resp.read(CHUNK):
                        out.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, expected_size)
        except urllib.error.HTTPError as exc:
            raise DownloadError(f"HTTP {exc.code} for {urllib.parse.urlsplit(url).path}") from exc
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise DownloadError(f"network error: {exc}") from exc


def install_file(
    url: str,
    dest: Path,
    entry: dict[str, Any],
    *,
    progress: Callable[[int, int], None] | None = None,
) -> None:
    """Download one file, verify it, and leave it at ``dest`` only if it matches."""
    part = dest.with_name(dest.name + ".part")
    download_file(url, part, expected_size=entry["size"], progress=progress)
    status = verify_file(part, entry)
    if status != "ok":
        part.unlink(missing_ok=True)  # a bad partial must not be resumed
        raise DownloadError(f"{entry['path']}: downloaded file failed the {status} check")
    os.replace(part, dest)


# --------------------------------------------------------------- output


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def model_size(model: dict[str, Any]) -> int:
    return sum(int(f["size"]) for f in model["files"])


def print_list(models: Sequence[dict[str, Any]], out: Any = None) -> None:
    out = out or sys.stdout
    rows = [("ID", "SLOT", "LICENSE", "NON-COMMERCIAL", "SIZE", "REQUIRED", "USED FOR")]
    for m in models:
        rows.append((
            m["id"], str(m["slot"]), str(m["license"]), "YES" if m["non_commercial"] else "no",
            human_size(model_size(m)), "optional" if m["optional"] else "required",
            ",".join(str(u) for u in m["used_for"]),
        ))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip(), file=out)
    total = sum(model_size(m) for m in models)
    print(f"Total: {human_size(total)} in {len(models)} model(s)", file=out)


def _progress_printer(label: str) -> Callable[[int, int], None] | None:
    if not sys.stderr.isatty():
        return None

    def show(done: int, total: int) -> None:
        pct = int(done * 100 / total) if total else 100
        print(f"\r  {label} {pct:3d}% ({human_size(done)} / {human_size(total)})", end="", file=sys.stderr)

    return show


# --------------------------------------------------------------- commands


def _iter_files(models: Sequence[dict[str, Any]], models_dir: Path) -> Iterator[tuple[dict[str, Any], dict[str, Any], Path]]:
    for m in models:
        for f in m["files"]:
            yield m, f, file_path(models_dir, m, f)


def cmd_verify(models: Sequence[dict[str, Any]], models_dir: Path) -> int:
    bad = 0
    for m, f, path in _iter_files(models, models_dir):
        status = verify_file(path, f)
        if status == "ok":
            print(f"ok       {m['id']}/{f['path']}")
        elif status == "missing" and m["optional"]:
            print(f"skipped  {m['id']}/{f['path']} (optional, not installed)")
        else:
            bad += 1
            print(f"{status.upper():8} {m['id']}/{f['path']}")
    if bad:
        print(f"{bad} file(s) missing or not matching.", file=sys.stderr)
        return EXIT_VERIFY_FAILED
    return EXIT_OK


def cmd_offline_check(models: Sequence[dict[str, Any]], models_dir: Path) -> int:
    missing: list[str] = []
    for m, f, path in _iter_files([m for m in models if not m["optional"]], models_dir):
        status = verify_file(path, f)
        if status != "ok":
            missing.append(f"{m['id']}/{f['path']} ({status})")
    if missing:
        print("Missing or invalid required model files:")
        for item in missing:
            print(f"  {item}")
        return EXIT_VERIFY_FAILED
    print("All required models are present and verified.")
    return EXIT_OK


def cmd_install(
    models: Sequence[dict[str, Any]],
    models_dir: Path,
    *,
    assume_yes: bool,
    base_url: str | None,
    input_fn: Callable[[str], str] | None = None,
) -> int:
    todo = [(m, f, p) for m, f, p in _iter_files(models, models_dir) if verify_file(p, f) != "ok"]
    if not todo:
        print("Everything is already installed and verified.")
        return EXIT_OK
    todo_models = [m for m in models if any(t[0] is m for t in todo)]
    need = sum(int(f["size"]) for _, f, _ in todo)
    print(f"Models folder: {models_dir}")
    print(f"To download: {len(todo)} file(s), {human_size(need)}")
    for m in todo_models:
        flag = "  NON-COMMERCIAL USE ONLY" if m["non_commercial"] else ""
        print(f"  - {m['id']}: {human_size(model_size(m))}, license {m['license']}{flag}")
    for m in todo_models:
        if m["non_commercial"]:
            print(
                f"\n*** {m['id']} is licensed {m['license']}: non-commercial use only. "
                "Do not use it in a commercial product or service. ***"
            )
    if not assume_yes:
        try:
            answer = (input_fn or input)("\nDownload now? [y/N] ").strip().lower()
        except (EOFError, OSError):
            answer = ""
        if answer not in ("y", "yes"):
            print("Cancelled. Nothing was downloaded.")
            return EXIT_DECLINED
    for m, f, path in todo:
        url = apply_base_url(f["url"], base_url)
        print(f"Downloading {m['id']}/{f['path']} ({human_size(int(f['size']))})")
        try:
            install_file(url, path, f, progress=_progress_printer(f["path"]))
        except DownloadError as exc:
            print(f"\nFailed: {exc}", file=sys.stderr)
            return EXIT_DOWNLOAD_FAILED
        if sys.stderr.isatty():
            print(file=sys.stderr)
    print("Done. All downloaded files were verified.")
    return EXIT_OK


# --------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Download and verify the local AI models listed in the model manifest.",
        epilog="Exit codes: 0 ok, 1 verify/offline check failed, 2 usage or manifest error, "
        "3 download failed, 4 download declined.",
    )
    p.add_argument("--manifest", help="path to models.yaml (default: app/config/models.yaml)")
    p.add_argument("--models-dir", help=f"install folder (default: ${MODELS_DIR_ENV}, then the per-user data dir)")
    p.add_argument("--only", action="append", default=[], metavar="SLOT", help="only this slot, e.g. D or A+B (repeat or comma list)")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask before downloading")
    p.add_argument("--with-optional", action="store_true", help="also install optional models")
    p.add_argument("--base-url", help="replace scheme and host of every download URL (mirror or test server)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="show every model with slot, license and size")
    mode.add_argument("--verify", action="store_true", help="hash-check installed files (no network)")
    mode.add_argument("--offline-check", action="store_true", help="exit 0 only if all required models are verified (no network)")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)
    except ManifestError as exc:
        print(f"manifest error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    models = select_models(manifest, args.only)
    if not models:
        print(f"no model matches --only {','.join(args.only)}", file=sys.stderr)
        return EXIT_USAGE
    if args.list:
        print_list(models)
        return EXIT_OK
    models_dir = resolve_models_dir(args.models_dir)
    if args.verify:
        return cmd_verify(models, models_dir)
    if args.offline_check:
        return cmd_offline_check(models, models_dir)
    if not args.with_optional:
        models = [m for m in models if not m["optional"]]
    return cmd_install(models, models_dir, assume_yes=args.yes, base_url=args.base_url)


if __name__ == "__main__":
    sys.exit(main())
