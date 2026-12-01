# Installer and portable zip (issue #49)

`coach.iss` is the Inno Setup script (works with 6 and 7). `build_installer.py` builds the installer
and the portable `.zip` from the same bundle folder (made by
`app/packaging/bundle/bundle.py`). Standard library only, Python 3.12.

## Prerequisites

- A built bundle at `dist/coach-bundle/` (see `app/packaging/bundle/README.md`).
  Build the launcher exe first so `AI Presentation Coach.exe` is in it.
- Inno Setup 6 or 7 installed by the repository owner (not needed for `--zip-only`).
  `iscc` is found on PATH, or in `Inno Setup 7` (preferred) or `Inno Setup 6` under `%ProgramFiles(x86)%`,
  `%ProgramFiles%` or `%LOCALAPPDATA%\Programs` (Inno Setup 7 installs per-user there).

## Commands

```
python app/packaging/installer/build_installer.py --dry-run     # plan only, exit 0
python app/packaging/installer/build_installer.py               # installer + zip
python app/packaging/installer/build_installer.py --zip-only    # zip only
python app/packaging/installer/build_installer.py --bundle-dir <dir> --out-dir <dir>
python app/packaging/installer/build_installer.py --variant gpu --bundle-dir <dir>  # bundle.py --gpu build
```

`--variant gpu` appends `-gpu` to the version in both file names and in `/DAppVersion`
(for example `AI-Presentation-Coach-0.1.1-gpu-portable.zip`).

Outputs go to the gitignored `app/packaging/installer/out/`:

- `AI-Presentation-Coach-Setup-<version>.exe`
- `AI-Presentation-Coach-<version>-portable.zip` (sorted entries, fixed
  timestamps, one top folder; unzip anywhere and run `AI Presentation Coach.exe`)

The version is read from `app/backend/pyproject.toml` and passed to `iscc` as
`/DAppVersion`. The script has no default for it and stops with an error without
it. The bundle folder is passed as `/DBundleDir`. No binaries are committed.

## What install does

- Per user, no admin (`PrivilegesRequired=lowest`). Default folder:
  `%LOCALAPPDATA%\Programs\AI Presentation Coach`.
- Copies the bundle into that folder, adds a Start Menu entry (current user) for
  `AI Presentation Coach.exe` (`start-coach.cmd` if the exe is not in the bundle),
  and registers an uninstaller in the install folder.
- Last page: an **unticked** option, "Download the AI models now". If ticked it runs
  `python\python.exe tools\install_models.py --manifest config\models.yaml` in a
  console window. That script shows each model's size and licence (CrisperWhisper is
  CC-BY-NC-4.0, non-commercial use only) and asks before downloading. The installer
  does not pass `--yes`. Skipped in silent installs. Weights are never bundled.
- The build is unsigned. Expect a SmartScreen warning; see
  `app/packaging/RELEASE_NOTES.md`.

## What uninstall does

Removes the install folder contents and the Start Menu entry. Nothing is written
outside the install folder, the Start Menu entry and the uninstall registry key.

The app data folder `%LOCALAPPDATA%\ai-presentation-coach` (downloaded models and
saved sessions) is **kept on purpose** so a reinstall does not re-download several
GB. Delete that folder yourself to remove it.

## Tests

From `app/backend`: `pytest ../packaging/installer/tests -q`. They do not run
`iscc`. The real installer build and a real install/uninstall are verified by hand.
