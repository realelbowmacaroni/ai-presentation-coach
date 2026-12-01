"""Build the Windows installer (Inno Setup) and the portable zip (issue #49).

Standard library only (Python 3.12). The version comes from one place:
``app/backend/pyproject.toml``. The same bundle folder feeds both outputs.

    python app/packaging/installer/build_installer.py --dry-run
    python app/packaging/installer/build_installer.py
    python app/packaging/installer/build_installer.py --zip-only
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
PYPROJECT = REPO_ROOT / "app" / "backend" / "pyproject.toml"
ISS_FILE = HERE / "coach.iss"
DEFAULT_BUNDLE = REPO_ROOT / "dist" / "coach-bundle"
DEFAULT_OUT = HERE / "out"
ZIP_STAMP = (1980, 1, 1, 0, 0, 0)  # fixed timestamp keeps the zip reproducible


def read_version(pyproject: Path = PYPROJECT) -> str:
    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        raise SystemExit(f"error: no [project] version in {pyproject.name}")
    return version


INNO_VERSIONS = ("7", "6")  # newest first


def find_iscc(env: dict[str, str] | None = None) -> Path | None:
    """PATH first, then Inno Setup 7 before 6 under the usual install roots."""
    env = os.environ if env is None else env
    on_path = shutil.which("iscc", path=env.get("PATH"))
    if on_path:
        return Path(on_path)
    roots = [Path(r) for r in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles")) if r]
    if env.get("LOCALAPPDATA"):
        roots.append(Path(env["LOCALAPPDATA"]) / "Programs")
    for version in INNO_VERSIONS:
        for root in roots:
            candidate = root / f"Inno Setup {version}" / "ISCC.exe"
            if candidate.is_file():
                return candidate
    return None


def iscc_command(iscc: str | Path, version: str, bundle_dir: Path, out_dir: Path) -> list[str]:
    return [
        str(iscc),
        f"/DAppVersion={version}",
        f"/DBundleDir={bundle_dir}",
        f"/O{out_dir}",
        str(ISS_FILE),
    ]


def zip_name(version: str) -> str:
    return f"AI-Presentation-Coach-{version}-portable.zip"


def zip_entries(bundle_dir: Path) -> list[Path]:
    return sorted((p for p in bundle_dir.rglob("*") if p.is_file()),
                  key=lambda p: p.relative_to(bundle_dir).as_posix())


def build_zip(bundle_dir: Path, out_dir: Path, version: str) -> Path:
    if not bundle_dir.is_dir():
        raise SystemExit(f"error: bundle folder not found: {bundle_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / zip_name(version)
    root = f"AI-Presentation-Coach-{version}"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in zip_entries(bundle_dir):
            arcname = f"{root}/{path.relative_to(bundle_dir).as_posix()}"
            info = zipfile.ZipInfo(arcname, ZIP_STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return target


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bundle-dir", type=Path, default=DEFAULT_BUNDLE,
                    help="assembled bundle folder (default: dist/coach-bundle)")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT,
                    help="output folder (default: app/packaging/installer/out)")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan and exit 0; builds nothing")
    ap.add_argument("--zip-only", action="store_true",
                    help="build only the portable zip (no Inno Setup needed)")
    ap.add_argument("--variant", default="",
                    help='suffix for the artifact names, e.g. "gpu" for a bundle.py --gpu build')
    args = ap.parse_args(argv)

    version = read_version() + (f"-{args.variant}" if args.variant else "")
    bundle_dir = args.bundle_dir.resolve()
    out_dir = args.out_dir.resolve()
    iscc = find_iscc()
    zip_path = out_dir / zip_name(version)

    if args.dry_run:
        print(f"version: {version}")
        print(f"bundle dir: {bundle_dir} ({'found' if bundle_dir.is_dir() else 'MISSING'})")
        print(f"iscc: {iscc if iscc else 'not found'}")
        if not args.zip_only:
            print("installer command: " + " ".join(iscc_command(iscc or "iscc", version, bundle_dir, out_dir)))
        print(f"zip plan: {zip_path} from {bundle_dir}")
        return 0

    if not bundle_dir.is_dir():
        print(f"error: bundle folder not found: {bundle_dir}\n"
              "Run app/packaging/bundle/bundle.py first, or pass --bundle-dir.", file=sys.stderr)
        return 2

    if not args.zip_only:
        if iscc is None:
            print("error: Inno Setup compiler (iscc) not found. Install Inno Setup 6 or 7 "
                  "(https://jrsoftware.org/isinfo.php) or add iscc to PATH. "
                  "Use --zip-only to build just the portable zip.", file=sys.stderr)
            return 3
        out_dir.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(iscc_command(iscc, version, bundle_dir, out_dir), check=False)
        if result.returncode != 0:
            print(f"error: iscc failed with exit code {result.returncode}", file=sys.stderr)
            return result.returncode

    built = build_zip(bundle_dir, out_dir, version)
    print(f"wrote {built}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
