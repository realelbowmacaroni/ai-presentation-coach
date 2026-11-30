# Launcher (issue #48)

Starts the bundled FastAPI server on `127.0.0.1` (a free port), waits until it
answers, and opens the UI on the start page (`/`, which leads to consent and then Upload) in its own desktop
window (pywebview on Edge WebView2, which is built into Windows 10/11; #141).
Closing the window stops the server. The server also stops if the launcher is
killed (on Windows the child is tied to a kill-on-close job object).

If pywebview can't load, or with `--browser`, the launcher opens the default
browser instead and keeps running until Ctrl+C. The bundle installs pywebview
from the pin in `../bundle/pins.json`.

## Expected install layout (produced by #47)

```
<install>/
  AI Presentation Coach.exe      built from launcher_stub.cs
  launcher/coach_launcher.py     this folder's script (or next to the exe)
  python/python.exe              embedded Python with the backend installed
  frontend/out/                  static frontend export
  ffmpeg/                        (not used by the launcher)
```

Without `python/` (dev checkout) the launcher uses the current interpreter and
`app/frontend/out` if it exists. The backend must be importable
(`pip install -e app/backend`).

## Usage

```
python coach_launcher.py [--port N] [--root DIR] [--timeout SECONDS]
                         [--browser] [--no-browser] [--dry-run]
                         [--pause-on-error]
```

- `--timeout` (default 60) is how long to wait for the server (packaging config).
- `--browser` opens the default browser instead of the desktop window.
- `--no-browser` opens no UI (server only).
- `--dry-run` prints the resolved python, command, port, URLs and UI mode, then exits 0.
- Readiness probe: `GET /api/settings` (no side effects). A dedicated `/api/health`
  route is proposed for the integrator; change `READY_PATH` once it exists.
- Failures (port in use, server exited early with the tail of its output, readiness
  timeout) print a clear message and exit 1.

## Build the exe

```
powershell -ExecutionPolicy Bypass -File build_launcher.ps1
```

Uses `csc.exe` from `%WINDIR%\Microsoft.NET\Framework64\v4.0.30319` (no download).
Output goes to the gitignored `build/` folder; the exe is never committed. It is a
windowed exe (no console); if the launcher fails, the error appears in a message box.

## Tests

From `app/backend`: `pytest ../packaging/launcher/tests -q`
