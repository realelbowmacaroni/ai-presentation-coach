"""Assemble the relocatable Windows bundle (embedded Python, backend, frontend, ffmpeg).

Standard library only. No PyInstaller. Model weights are never bundled: the bundle
ships the model installer (app/packaging/models/install_models.py) for the installer
or first run to call. Pins (URL, version, checksum) live in pins.json.

    python bundle.py --dry-run
    python bundle.py --cache-dir <dir>            # real build: downloads, needs owner approval
    python bundle.py --offline --cache-dir <dir>  # only already-cached files
    python bundle.py --gpu --cache-dir <dir>      # NVIDIA GPU build (CUDA torch, see pins.json "gpu")
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
PINS_PATH = HERE / "pins.json"
MODELS_SRC = REPO_ROOT / "app" / "packaging" / "models"
MODELS_YAML = REPO_ROOT / "app" / "config" / "models.yaml"
THRESHOLDS_YAML = REPO_ROOT / "app" / "config" / "thresholds.yaml"
# coach/config.py resolves DEFAULT_PATH as parents[3]/config/thresholds.yaml. Installed at
# python/Lib/site-packages/coach/config.py that is python/config/thresholds.yaml (not
# <bundle>/config), so the bundle mirrors the file there until config.py has an override.
THRESHOLDS_BUNDLE_REL = "python/config/thresholds.yaml"
LAUNCHER_DIR = REPO_ROOT / "app" / "packaging" / "launcher"
LAUNCHER_EXE = "AI Presentation Coach.exe"
BUNDLE_NAME = "coach-bundle"
GPU_LOCK_NAME = "requirements-gpu.lock"  # written into the wheel cache by --gpu, never into git
CHUNK = 1024 * 1024

# The backend's default static dir resolves inside python\, so the launcher passes
# the bundled frontend explicitly instead of relying on it.
LAUNCHER = (
    "@echo off\r\n"
    "rem Start the local backend and the static frontend on 127.0.0.1.\r\n"
    'set "ROOT=%~dp0"\r\n'
    'set "PATH=%ROOT%bin;%PATH%"\r\n'
    '"%ROOT%python\\python.exe" -c "import uvicorn; from pathlib import Path; '
    "from coach.api import app as a; "
    "uvicorn.run(a.create_app(static_dir=Path(r'%ROOT%frontend\\out'), "
    "allowed_hosts=a.LOOPBACK_HOSTS), "
    'host=a.HOST, port=a.PORT)"\r\n'
)


class BundleError(RuntimeError):
    pass


# ---------------------------------------------------------------- pins / hashing


def load_pins(path: Path = PINS_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def file_digest(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def verify_file(path: Path, sha256: str | None, md5: str | None = None) -> str:
    """Check a file against its pin; delete it and raise on mismatch.

    Returns the computed SHA-256. When the pin has no SHA-256, the MD5 is required.
    """
    actual = file_digest(path, "sha256")
    if sha256:
        if actual.lower() != sha256.lower():
            path.unlink(missing_ok=True)
            raise BundleError(f"SHA-256 mismatch for {path.name}: expected {sha256}, got {actual}")
        return actual
    if not md5:
        raise BundleError(f"No SHA-256 or MD5 pin for {path.name}")
    actual_md5 = file_digest(path, "md5")
    if actual_md5.lower() != md5.lower():
        path.unlink(missing_ok=True)
        raise BundleError(f"MD5 mismatch for {path.name}: expected {md5}, got {actual_md5}")
    return actual


# ---------------------------------------------------------------- helpers


def patch_pth(text: str, site_packages: str = "Lib/site-packages") -> str:
    """Enable site and the site-packages folder in an embedded-Python ._pth file."""
    sp = site_packages.replace("/", "\\")
    lines = [ln for ln in text.splitlines() if ln.strip() not in ("#import site", "import site")]
    if sp not in (ln.strip() for ln in lines):
        lines.append(sp)
    lines.append("import site")
    return "\r\n".join(lines) + "\r\n"


def dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def human(n: int) -> str:
    size = float(n)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    root = dest.resolve()
    for info in zf.infolist():
        target = (dest / info.filename).resolve()
        if root != target and root not in target.parents:
            raise BundleError(f"Unsafe path in archive: {info.filename}")
    zf.extractall(dest)


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as resp, part.open("wb") as out:
        shutil.copyfileobj(resp, out, CHUNK)
    part.replace(dest)


def fetch(pin: dict, cache_dir: Path, offline: bool) -> tuple[Path, str]:
    """Return (verified cached file, sha256), downloading when allowed."""
    name = pin["url"].rsplit("/", 1)[-1]
    dest = cache_dir / name
    if not dest.exists():
        if offline:
            raise BundleError(f"--offline: {name} is not in the cache ({cache_dir})")
        print(f"  downloading {pin['url']}")
        download(pin["url"], dest)
    else:
        print(f"  using cached {dest.name}")
    return dest, verify_file(dest, pin.get("sha256"), pin.get("md5"))


def gpu_lock_text(lock_text: str, gpu: dict) -> str:
    """Return the lock with the CPU torch entry swapped for the pinned CUDA wheel (--gpu).

    Every other line, hashes included, is kept, so the GPU bundle differs from the CPU
    bundle only in the torch wheel.
    """
    name = gpu["replaces"]
    kept: list[str] = []
    skipping = found = False
    for line in lock_text.splitlines():
        if skipping and line.startswith((" ", "\t")):
            continue  # the replaced entry's --hash continuation lines
        skipping = False
        if line.startswith(f"{name}=="):
            skipping = found = True
            continue
        kept.append(line)
    if not found:
        raise BundleError(f"--gpu: no '{name}==' entry in the lock file to replace")
    kept.append(f"{gpu['requirement']} \\")
    kept.append(f"    --hash=sha256:{gpu['sha256']}")
    return "\n".join(kept) + "\n"


def pip_commands(
    pins: dict, wheel_dir: Path, site_packages: Path, backend: Path, lock: Path | None = None
) -> list[list[str]]:
    be = pins["backend"]
    base = [sys.executable, "-m", "pip"]
    target = ["--target", str(site_packages), "--no-compile"]  # no build-Python .pyc
    plat = [
        "--platform", be["pip_platform"],
        "--python-version", be["pip_python_version"],
        "--implementation", "cp",
        "--abi", be["pip_abi"],
        "--only-binary=:all:",
    ]  # fmt: skip
    cmds = [base + ["wheel", "--no-deps", "--wheel-dir", str(wheel_dir), str(backend)]]
    spec = "coach[" + ",".join(be["extras"]) + "]" if be["extras"] else "coach"
    # An explicit lock (the --gpu one) is used as given; build() writes it before installing.
    if lock is None and (HERE / be["lock_file"]).exists():
        lock = HERE / be["lock_file"]
    if lock is not None:
        cmds.append(base + ["install", *target, *plat, "--no-deps", "-r", str(lock)])
        # --no-index: an unrelated PyPI project is also named "coach" and would outrank our wheel.
        cmds.append(base + ["install", *target, "--no-deps", "--no-index", "--find-links", str(wheel_dir), "coach"])
    else:
        cmds.append(base + ["install", *target, *plat, "--find-links", str(wheel_dir), spec])
    ui = pins.get("launcher") or {}
    if ui.get("build_from_source"):
        # Pure-Python sdists only (no compiled code), so a host-built wheel is portable.
        cmds.append(base + ["wheel", "--no-deps", "--wheel-dir", str(wheel_dir), *ui["build_from_source"]])
    if ui.get("packages"):
        cmds.append(base + ["install", *target, *plat, "--find-links", str(wheel_dir), *ui["packages"]])
    return cmds


def plan(args: argparse.Namespace, pins: dict) -> list[str]:
    out = args.out
    py = pins["python"]
    sp = out / "python" / py["site_packages"]
    steps = [
        (
            f"1. Download+verify Python {py['version']}: {py['url']}"
            f"\n     pin: sha256={py['sha256']} md5={py.get('md5')}"
            f"\n     cache: {args.cache_dir}"
        ),
        f"2. Unzip embedded Python into {out / 'python'}",
        f"3. Patch {py['pth_name']}: add import site and {py['site_packages'].replace('/', chr(92))}",
        f"4. Build the backend wheel and install it with its deps into {sp}",
    ]
    lock = None
    if args.gpu:
        lock = args.cache_dir / "wheels" / GPU_LOCK_NAME
        gpu = pins["gpu"]
        steps.append(
            f"     --gpu: write {lock} = {pins['backend']['lock_file']} with the "
            f"'{gpu['replaces']}' entry swapped for\n       {gpu['requirement']}"
            f"\n       pin: sha256={gpu['sha256']}"
        )
        cb = gpu["ctranslate2_cublas"]
        steps.append(
            f"     --gpu: download+verify {cb['version']}: {cb['url']}\n       pin: sha256={cb['sha256']}"
            f"\n       extract {', '.join(m.rsplit('/', 1)[-1] for m in cb['members'])} -> {sp / cb['dest']}"
        )
    for cmd in pip_commands(pins, args.cache_dir / "wheels", sp, args.backend, lock):
        steps.append("     $ " + " ".join(cmd))
    steps += [
        (
            f"5. Copy frontend export {args.frontend} -> {out / 'frontend' / 'out'}"
            " (run `npm run build` first)"
        ),
        (
            f"6. Download+verify ffmpeg {pins['ffmpeg']['version']}: {pins['ffmpeg']['url']}"
            f"\n     pin: sha256={pins['ffmpeg']['sha256']}"
        ),
        (
            f"7. Extract {pins['ffmpeg']['exe_member']} -> {out / 'bin' / 'ffmpeg.exe'}"
            "\n     and "
            f"{pins['ffmpeg']['ffprobe_member']} -> {out / 'bin' / 'ffprobe.exe'}"
        ),
        (
            f"8. Copy model installer (models are NOT bundled): {MODELS_SRC / 'install_models.py'} "
            f"-> {out / 'tools'}, {MODELS_YAML} -> {out / 'config'}; "
            f"copy {THRESHOLDS_YAML} -> {out / THRESHOLDS_BUNDLE_REL} (where coach.config looks)"
        ),
        (
            f"9. Copy launcher {LAUNCHER_DIR / 'coach_launcher.py'} -> {out / 'launcher'} and, if "
            f"built, {LAUNCHER_DIR / 'build' / LAUNCHER_EXE} -> {out} "
            "(warns and continues if missing; start-coach.cmd stays the fallback)"
        ),
        f"10. Write {out / 'start-coach.cmd'} and {out / 'BUNDLE_MANIFEST.json'}; print total size",
    ]
    return steps


# ---------------------------------------------------------------- build


def copy_launcher(out: Path, launcher_dir: Path = LAUNCHER_DIR) -> dict:
    """Copy the launcher script and built exe into the bundle; warn when absent."""
    result = {"script": False, "exe": False}
    script = launcher_dir / "coach_launcher.py"
    exe = launcher_dir / "build" / LAUNCHER_EXE
    if script.is_file():
        (out / "launcher").mkdir(parents=True, exist_ok=True)
        shutil.copy2(script, out / "launcher" / script.name)
        result["script"] = True
    else:
        print(f"WARNING: launcher source not found ({script}); using start-coach.cmd only.")
    if exe.is_file():
        shutil.copy2(exe, out / LAUNCHER_EXE)
        result["exe"] = True
    else:
        print(f"WARNING: built launcher exe not found ({exe}); skipping.")
    return result


def extract_ffmpeg(zip_path: Path, bin_dir: Path, ff: dict) -> dict:
    """Extract ffmpeg.exe and ffprobe.exe (and the license) into bin_dir; return their SHA-256."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    with zipfile.ZipFile(zip_path) as zf:
        for key, name in (("exe_member", "ffmpeg.exe"), ("ffprobe_member", "ffprobe.exe")):
            with zf.open(ff[key]) as src, (bin_dir / name).open("wb") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
            hashes[name] = file_digest(bin_dir / name, "sha256")
        if ff.get("license_member") in zf.namelist():
            (bin_dir / "ffmpeg-LICENSE.txt").write_bytes(zf.read(ff["license_member"]))
    return hashes


def extract_cublas(wheel: Path, site_packages: Path, pin: dict) -> dict:
    """--gpu: put the CUDA 12 cuBLAS DLLs where ctranslate2 loads them; return their SHA-256."""
    dest = site_packages / pin["dest"]
    if not dest.is_dir():
        raise BundleError(f"--gpu: {pin['dest']} is not installed, cannot add cuBLAS to it")
    hashes = {}
    with zipfile.ZipFile(wheel) as zf:
        for member in pin["members"]:
            name = member.rsplit("/", 1)[-1]
            with zf.open(member) as src, (dest / name).open("wb") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
            hashes[name] = file_digest(dest / name, "sha256")
        if pin.get("license_member") in zf.namelist():
            (dest / "cublas-LICENSE.txt").write_bytes(zf.read(pin["license_member"]))
    return hashes


def copy_thresholds(out: Path, src: Path = THRESHOLDS_YAML) -> str:
    """Copy thresholds.yaml to where the installed coach.config resolves it."""
    if not src.is_file():
        raise BundleError(f"thresholds.yaml not found: {src}")
    dest = out / Path(THRESHOLDS_BUNDLE_REL)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return THRESHOLDS_BUNDLE_REL


def write_manifest(
    out: Path,
    pins: dict,
    hashes: dict,
    total: int,
    pip_list: list,
    launcher: dict | None = None,
    config_files: list[str] | None = None,
    variant: str = "cpu",
) -> Path:
    manifest = {
        "schema": 1,
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "variant": variant,
        "pins": pins,
        "sha256": hashes,
        "total_size_bytes": total,
        "total_size_human": human(total),
        "installed_packages": pip_list,
        "launcher": launcher or {"script": False, "exe": False},
        "config_files": config_files or [],
        "models_bundled": False,
        "models_note": (
            "Model weights are NOT bundled. Call: python\\python.exe tools\\install_models.py "
            "--manifest config\\models.yaml (see app/packaging/models/README.md)."
        ),
    }
    path = out / "BUNDLE_MANIFEST.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def build(args: argparse.Namespace, pins: dict) -> int:
    out: Path = args.out
    if not (args.frontend / "index.html").is_file():
        raise BundleError(
            f"Frontend export not found at {args.frontend}. Run `npm run build` in app/frontend."
        )
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    py_zip, py_sha = fetch(pins["python"], args.cache_dir, args.offline)
    ff_zip, ff_sha = fetch(pins["ffmpeg"], args.cache_dir, args.offline)

    if out.exists():
        shutil.rmtree(out)
    py_dir = out / "python"
    py_dir.mkdir(parents=True)
    with zipfile.ZipFile(py_zip) as zf:
        safe_extract(zf, py_dir)
    pth = py_dir / pins["python"]["pth_name"]
    pth.write_text(patch_pth(pth.read_text(encoding="utf-8"), pins["python"]["site_packages"]))
    sp = py_dir / pins["python"]["site_packages"]
    sp.mkdir(parents=True, exist_ok=True)

    wheels = args.cache_dir / "wheels"
    wheels.mkdir(exist_ok=True)
    lock = None
    if args.gpu:
        lock = wheels / GPU_LOCK_NAME
        cpu_lock = (HERE / pins["backend"]["lock_file"]).read_text(encoding="utf-8")
        lock.write_text(gpu_lock_text(cpu_lock, pins["gpu"]), encoding="utf-8")
    for cmd in pip_commands(pins, wheels, sp, args.backend, lock):
        print("  $", " ".join(cmd))
        subprocess.run(cmd, check=True)
    cublas_hashes = {}
    if args.gpu:
        cublas_pin = pins["gpu"]["ctranslate2_cublas"]
        cublas_whl, cublas_sha = fetch(cublas_pin, args.cache_dir, args.offline)
        cublas_hashes = {"cublas_wheel": cublas_sha, **extract_cublas(cublas_whl, sp, cublas_pin)}

    shutil.copytree(args.frontend, out / "frontend" / "out")

    ff_hashes = extract_ffmpeg(ff_zip, out / "bin", pins["ffmpeg"])

    (out / "tools").mkdir()
    (out / "config").mkdir()
    shutil.copy2(MODELS_SRC / "install_models.py", out / "tools" / "install_models.py")
    shutil.copy2(MODELS_YAML, out / "config" / "models.yaml")
    config_files = ["config/models.yaml", copy_thresholds(out)]
    launcher = copy_launcher(out)
    (out / "start-coach.cmd").write_bytes(LAUNCHER.encode("ascii"))

    listing = subprocess.run(
        [sys.executable, "-m", "pip", "list", "--path", str(sp), "--format=json"],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    pip_list = json.loads(listing.stdout) if listing.returncode == 0 and listing.stdout else []
    hashes = {
        "python_zip": py_sha,
        "ffmpeg_zip": ff_sha,
        "ffmpeg_exe": ff_hashes["ffmpeg.exe"],
        "ffprobe_exe": ff_hashes["ffprobe.exe"],
        **cublas_hashes,
    }
    total = dir_size(out)
    variant = pins["gpu"]["variant"] if args.gpu else "cpu"
    write_manifest(out, pins, hashes, total, pip_list, launcher, config_files, variant)
    print(f"Bundle ready: {out}\nTotal size: {human(total)} ({total} bytes)")
    print(f"ffmpeg.exe SHA-256: {hashes['ffmpeg_exe']}")
    print(f"ffprobe.exe SHA-256: {hashes['ffprobe_exe']}")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    dist = REPO_ROOT / "dist"
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the plan, no network, no writes")
    ap.add_argument("--offline", action="store_true", help="use only already-cached downloads")
    ap.add_argument("--cache-dir", type=Path, default=dist / "bundle-cache")
    ap.add_argument("--out", type=Path, default=dist / BUNDLE_NAME)
    ap.add_argument("--pins", type=Path, default=PINS_PATH)
    ap.add_argument("--backend", type=Path, default=REPO_ROOT / "app" / "backend")
    ap.add_argument("--frontend", type=Path, default=REPO_ROOT / "app" / "frontend" / "out")
    ap.add_argument(
        "--gpu", action="store_true",
        help='NVIDIA GPU build: install the CUDA torch wheel pinned in pins.json "gpu"',
    )  # fmt: skip
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    pins = load_pins(args.pins)
    if args.dry_run:
        print("DRY RUN: no network, nothing written.")
        for step in plan(args, pins):
            print(step)
        return 0
    try:
        return build(args, pins)
    except (BundleError, subprocess.CalledProcessError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
