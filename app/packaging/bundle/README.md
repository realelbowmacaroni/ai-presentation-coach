# Bundle script

`bundle.py` assembles a relocatable Windows folder: embedded Python, the backend
and its dependencies, the static frontend, and `ffmpeg.exe`. No PyInstaller, no
single-file bundle. Standard library only (Python 3.12 on the build machine).

**Running the real build downloads files and needs owner approval.** The dry run
does not touch the network.

## Run it

```
cd app/frontend && npm run build        # produces app/frontend/out
python app/packaging/bundle/bundle.py --dry-run
python app/packaging/bundle/bundle.py --cache-dir <dir>   # real build
python app/packaging/bundle/bundle.py --offline --cache-dir <dir>   # cache only
```

Defaults: output `dist/coach-bundle/`, cache `dist/bundle-cache/`. `dist/` is
gitignored. The build machine needs `pip` with network access (it installs
Windows wheels with `--platform win_amd64 --only-binary=:all:`).

## Layout produced

```
coach-bundle/
  python/                 embedded Python; python312._pth patched (import site, Lib\site-packages)
    Lib/site-packages/    coach + locked runtime deps
  frontend/out/           static export of app/frontend
  bin/ffmpeg.exe          pinned ffmpeg (LGPL static build) + ffmpeg-LICENSE.txt
  bin/ffprobe.exe         ffprobe from the same zip (the backend needs both)
  tools/install_models.py AI model installer (copied from app/packaging/models)
  config/models.yaml      model manifest (copied from app/config)
  launcher/coach_launcher.py  desktop launcher source (from app/packaging/launcher)
  AI Presentation Coach.exe   built launcher, if app/packaging/launcher/build/ has it
  start-coach.cmd         fallback launcher
  BUNDLE_MANIFEST.json    pins, SHA-256 values, sizes, installed packages
```

The build copies `launcher/coach_launcher.py` and, when present, the exe built by
`app/packaging/launcher/build_launcher.ps1`. If the launcher source is missing the
build prints a warning and continues. `BUNDLE_MANIFEST.json` records which were
copied. Build the launcher before the bundle to get the exe.

Start the backend with `start-coach.cmd` (fallback entry). It puts `bin\` on PATH and starts
uvicorn with the bundled frontend. `python\python.exe -m coach.api.app` also
starts the API, but it looks for the frontend inside `python\` and will not
find it; use the launcher.

## Models are not bundled

Weights never go in the bundle. The installer or first run calls the model
installer (see `app/packaging/models/README.md`):

```
python\python.exe tools\install_models.py --manifest config\models.yaml --yes
```

## Pins

Everything pinned lives in `pins.json`:

| Item | Pin |
|------|-----|
| Python embeddable 3.12.10 (amd64) | URL, MD5. python.org publishes no SHA-256, so `sha256` is `null` with a reason. The build checks MD5 and records the computed SHA-256 in the manifest. |
| ffmpeg n8.1.3 (BtbN autobuild-2026-10-31-12-59, win64 lgpl) | URL, SHA-256 from the release's `checksums.sha256`. |

A mismatch deletes the file and fails the build.

### Bump a pin

1. Edit `version`, `url`, the checksum and `source_page` in `pins.json`. Use a
   fixed release URL, never `latest`. For ffmpeg also update `exe_member`, `ffprobe_member` and
   `license_member` (the folder name inside the zip).
2. Copy the checksum from the publisher's page, never from your own download.
3. Run `--dry-run`, then the tests: `pytest app/packaging/bundle/tests`.

3.12.10 is the last 3.12 release python.org ships Windows binaries for.

### Backend dependency lock

`app/packaging/bundle/requirements.lock` is committed. The build installs it with
`--no-deps` and hash checking, then the `coach` wheel. Without it, pip resolves
`coach[pdf,keyring,speech,vision]` at build time (unlocked) and the manifest
records what was installed.

Regenerate it from the repo root with pip's resolver (scratch folder outside the repo):

```
python -m pip install --dry-run --ignore-installed --quiet --report <scratch>/report.json \
  --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 \
  --only-binary=:all: --target <scratch>/t "./app/backend[pdf,keyring,speech,vision]"
```

Then write one `name==version` plus `--hash=sha256:...` entry per resolved
distribution except `coach`, sorted by name.

The lock pins exactly one OpenCV distribution, `opencv-contrib-python`, which
mediapipe requires. Never add `opencv-python-headless` (or `opencv-python`)
alongside it: they all provide `cv2` and clash.

### GPU build (`--gpu`)

The `torch` wheel in the lock comes from PyPI, which publishes only the CPU build
for Windows. With it, `torch.cuda.is_available()` is false, so CrisperWhisper and
faster-whisper (Slot A+B) both run on the CPU even on a PC with an NVIDIA GPU.

```
python app/packaging/bundle/bundle.py --gpu --cache-dir <dir> --out <dir>
```

`--gpu` writes `requirements-gpu.lock` into the wheel cache (never into git): the
committed lock with only the `torch` entry swapped for the CUDA wheel pinned in
`pins.json` under `gpu` (same torch version, PyTorch's `cu132` index, SHA-256 from
that index). Everything else installs from the same hashes as the CPU build, and
`BUNDLE_MANIFEST.json` records `"variant": "gpu"`.

- faster-whisper's engine, ctranslate2 4.9.1, is built against CUDA 12 and loads
  `cublas64_12.dll` only from its own package folder, while the torch wheel ships
  CUDA 13. `--gpu` therefore also downloads NVIDIA's `nvidia-cublas-cu12` wheel
  (pinned under `gpu.ctranslate2_cublas`) and copies `cublas64_12.dll`,
  `cublasLt64_12.dll` and the NVIDIA licence into `site-packages/ctranslate2/`.
- The CUDA runtime ships inside the torch wheel, so the bundle is about 3.5 GB larger.
- The PC needs an NVIDIA driver that supports CUDA 13.2. Without one, torch reports
  no GPU and the app falls back to the CPU, the same as the CPU build.
- MediaPipe (Slot D) runs on the CPU in both builds.
- To bump it, update `requirement` and `sha256` together. Keep the torch version
  equal to the lock's (`test_gpu_pin_matches_locked_torch_version` checks this).

Package it with `build_installer.py --variant gpu` so the file names say `-gpu`.

PyTorch is installed only as the existing dependency of accelerate/transformers
(speech extra, CrisperWhisper); this script does not add it separately.
