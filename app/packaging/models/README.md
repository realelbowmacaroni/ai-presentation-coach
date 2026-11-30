# AI model installer

`install_models.py` downloads the local AI models the app needs. It reads the
manifest `app/config/models.yaml`. No model weights live in the repository. Models
reach users only through this script and the first-run downloader (#37).

It needs Python 3.12 and `pyyaml`. Nothing else.

## What it does

1. Reads the manifest and checks its schema.
2. Shows each model's size and license, and asks before it downloads.
3. Downloads into the per-user models folder, one file at a time.
4. Streams to a `.part` file. If a download stops, the next run resumes it with an
   HTTP `Range` request.
5. Checks the hash. Only a file that matches is renamed into place. A bad file is
   deleted and the run fails.

Files that are already installed and verified are skipped.

## Usage

```
python install_models.py --list
python install_models.py                  # asks first
python install_models.py --yes            # unattended
python install_models.py --only D         # one slot (repeat the flag or use a comma list)
python install_models.py --verify         # hash-check installed files, no network
python install_models.py --offline-check  # exit 0 only if every required model is verified
```

Other flags:

- `--manifest PATH` uses another manifest. The default is `../../config/models.yaml`
  relative to the script.
- `--models-dir PATH` sets the install folder.
- `--with-optional` also installs models marked `optional`. None are optional yet.
- `--base-url URL` swaps the scheme and host of every download URL. Use it for a
  mirror or a local test server.

### Models folder

The first match wins:

1. `--models-dir`
2. the `COACH_MODELS_DIR` environment variable
3. Windows: `%LOCALAPPDATA%\ai-presentation-coach\models`
4. other systems: `$XDG_DATA_HOME/ai-presentation-coach/models`, or
   `~/.local/share/ai-presentation-coach/models`

The MediaPipe files (`pose_landmarker_lite.task`, `hand_landmarker.task`,
`face_landmarker.task`) sit directly in the models folder. That is where the
gesture and facing analyzers look for them
(`COACH_MODELS_DIR`). The Whisper models go in subfolders.

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success. Everything asked for is installed and verified. |
| 1 | `--verify` or `--offline-check` found a missing or mismatched file. |
| 2 | Usage or manifest error. |
| 3 | A download failed, or a downloaded file did not match its hash. |
| 4 | The user declined the prompt. Nothing was downloaded. |

## Manifest fields

Top level: `schema_version` (now `1`), `models_dir` (describes the default folder
and the env override), `models` (list).

Per model:

| Field | Meaning |
|-------|---------|
| `id` | Unique name. |
| `slot` | Model slot: `A+B`, `D`. Used by `--only`. |
| `used_for` | Metric ids the model feeds. |
| `source` | `type: huggingface` with `repo` and a pinned 40-character commit `revision`, or `type: url` with `origin`. |
| `files` | List of `path`, `url`, `size` (bytes) and one hash key. |
| `license` | SPDX-style license name. |
| `non_commercial` | `true` if the license bars commercial use. |
| `optional` | `true` if the app works without it. |
| `target` | Subfolder under the models folder. `.` means the folder itself. |

ffmpeg, parselmouth and PyMuPDF are not models, so they are not listed. #47 bundles
ffmpeg. BYOK providers are not listed either.

## Hash policy

Pins, sizes and hashes come from the publishers' metadata APIs. No model file was
downloaded to produce them.

- Hugging Face: the commit sha from `/api/models/<repo>/revision/<branch>`, and file
  sizes and hashes from `/api/models/<repo>/tree/<sha>`.
- MediaPipe: Google Cloud Storage object metadata, with the `/1/` version path
  (the `latest` path has the same size and hash today).

Every file has exactly one hash key:

- `sha256` for the large weight files. Hugging Face stores these in LFS and
  publishes the SHA-256.
- `git_sha1` for small Hugging Face files that are not in LFS. Hugging Face only
  publishes the git blob id for them. The installer computes the same blob id
  (`sha1("blob <size>\0" + bytes)`) and compares.
- `md5` for the MediaPipe `.task` files. Google Cloud Storage only publishes MD5
  and CRC32C for them.

The verifier takes whichever key a file has and prefers `sha256`. It also checks the
size first. Re-pin a model only by editing the manifest, from the same APIs.

## CrisperWhisper is non-commercial

`crisperwhisper-v1` (`nyrahealth/CrisperWhisper`) is licensed CC-BY-NC-4.0. It is
flagged `non_commercial: true`. The installer prints a clear warning before it
asks to download it. Do not ship or run it in a commercial product or service. The
Hugging Face repo name redirects to its current owner; the URLs stay pinned to the
commit.

Stock or prompted Whisper is never used for filler words (S3). It is not in the
manifest.

## How other issues should call it

**#37 (first-run downloader, `coach.models.download`).** Either:

- import the script by path and use `load_manifest()`, `select_models()`,
  `resolve_models_dir()` and `verify_file()`, or
- keep the script as the CLI and replace only `download_file(url, part, *,
  expected_size, progress, timeout)`. The caller verifies the hash after it returns
  and renames the file, so a replacement only has to put the bytes in `part`.

**#47 / #49 (Inno Setup installer and launcher).**

- After install: `python install_models.py --yes`.
- At launch: `python install_models.py --offline-check`. A non-zero exit means the
  app should offer to run the installer or the first-run downloader. It uses no
  network.
- Set `COACH_MODELS_DIR` to the same folder for the app and the installer.

## Tests

`app/backend/tests/test_install_models.py` loads the script by file path. It checks
the real manifest, hash verification, `--list`, `--only`, and a download with
resume against a local HTTP server. It never uses the network or real weights.
