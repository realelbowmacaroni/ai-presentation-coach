"""Default section 4.6 retention: raw media is auto-deleted.

After local feature extraction finishes (or fails) the uploaded raw video/audio
and temp frames are deleted, keeping only the section 4.3 JSON events. Deletion
only ever happens inside the app's own upload/temp directory; any path outside
it is refused.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path


class RetentionError(ValueError):
    """Raised when a deletion is refused (path outside the upload directory)."""


def _root(upload_dir: str | os.PathLike[str]) -> Path:
    root = Path(upload_dir).resolve()
    if root == Path(root.anchor) or root == Path.home().resolve():
        raise RetentionError("upload directory is too broad to manage safely")
    return root


def _checked(path: str | os.PathLike[str], root: Path) -> Path:
    """Resolve the parent (not the leaf, so a symlink is removed, never followed)
    and require the target to sit strictly inside ``root``."""
    p = Path(path)
    target = p.parent.resolve() / p.name
    try:
        rel = target.relative_to(root)
    except ValueError:
        raise RetentionError("refusing to delete a path outside the upload directory") from None
    if not rel.parts:
        raise RetentionError("refusing to delete the upload directory itself")
    return target


def _remove(target: Path) -> bool:
    if target.is_symlink() or target.is_file():
        target.unlink(missing_ok=True)
        return True
    if target.is_dir():
        shutil.rmtree(target, ignore_errors=True)
        return True
    return False


def purge_after_extraction(
    paths: Iterable[str | os.PathLike[str]], upload_dir: str | os.PathLike[str]
) -> list[Path]:
    """Delete raw media / temp frames. All paths are validated before anything is
    deleted, so one bad path refuses the whole call. Returns what was removed."""
    root = _root(upload_dir)
    targets = [_checked(p, root) for p in paths]
    return [t for t in targets if _remove(t)]


@contextmanager
def purge_on_exit(
    paths: Iterable[str | os.PathLike[str]], upload_dir: str | os.PathLike[str]
) -> Iterator[None]:
    """Run extraction inside this block: media is purged on success and on failure."""
    items = list(paths)
    root = _root(upload_dir)
    for p in items:
        _checked(p, root)  # fail before extraction starts
    try:
        yield
    finally:
        purge_after_extraction(items, upload_dir)


def startup_sweep(upload_dir: str | os.PathLike[str]) -> list[Path]:
    """Remove orphaned temp media left by a crashed run. Call once at startup,
    before any job is accepted. Only the contents of ``upload_dir`` are touched."""
    root = _root(upload_dir)
    if not root.is_dir():
        return []
    return [t for t in (_checked(child, root) for child in list(root.iterdir())) if _remove(t)]
