"""Launcher for the bundled AI Presentation Coach server.

Starts the FastAPI app on 127.0.0.1 (free port), waits until it answers, opens
the UI in a desktop window (pywebview on Edge WebView2), and stops the server
when the window closes. Without pywebview, or with --browser, it opens the
default browser instead. Stdlib only, plus the optional pywebview import.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shlex
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import MutableMapping
from pathlib import Path

HOST = "127.0.0.1"  # loopback only; never 0.0.0.0
READY_PATH = "/api/settings"  # cheap, side-effect-free GET that exists today
UI_PATH = "/"  # start page; its Start button leads to consent, which leads to Upload
WINDOW_TITLE = "AI Presentation Coach"
WINDOW_SIZE = (1200, 860)
WINDOW_MIN_SIZE = (900, 640)
DEFAULT_READY_TIMEOUT_S = 60.0  # packaging config: cold start of a bundled Python
POLL_INTERVAL_S = 0.25
STOP_GRACE_S = 5.0
STDERR_TAIL_LINES = 15
INSTANCE_FILE = "ai-presentation-coach-instance.json"  # in the per-user temp folder
INSTANCE_TIMEOUT_S = 2.0

# Run inside the child interpreter. argv: port, static_dir ("" = app default).
SERVER_CODE = (
    "import sys, uvicorn\n"
    "from pathlib import Path\n"
    "from coach.api.app import create_app, LOOPBACK_HOSTS\n"
    "port, static = int(sys.argv[1]), sys.argv[2]\n"
    "app = create_app(static_dir=Path(static) if static else None,\n"
    "                 allowed_hosts=LOOPBACK_HOSTS)\n"
    f"uvicorn.run(app, host={HOST!r}, port=port, log_level='warning')\n"
)


class LauncherError(Exception):
    """A startup failure with a message that is safe to show to the user."""


def find_free_port(host: str = HOST) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def port_is_free(port: int, host: str = HOST) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
        except OSError:
            return False
        return True


def install_root(script: Path) -> Path:
    """Install folder: the script folder, or its parent if python/ lives there."""
    here = script.resolve().parent
    for candidate in (here, here.parent):
        if (candidate / "python").is_dir():
            return candidate
    return here


def resolve_python(root: Path, fallback: str | None = None) -> Path:
    """Embedded interpreter under <root>/python, else the current interpreter."""
    for name in ("python.exe", "python"):
        candidate = root / "python" / name
        if candidate.is_file():
            return candidate
    return Path(fallback or sys.executable)


def resolve_static_dir(root: Path) -> Path | None:
    """Bundled frontend at <root>/frontend/out; dev checkout at app/frontend/out."""
    dev = Path(__file__).resolve().parents[2] / "frontend" / "out"
    for candidate in (root / "frontend" / "out", dev):
        if candidate.is_dir():
            return candidate
    return None


def build_command(python: Path, port: int, static_dir: Path | None) -> list[str]:
    return [str(python), "-c", SERVER_CODE, str(port), str(static_dir or "")]


def build_env(root: Path, base: dict[str, str] | None = None) -> dict[str, str] | None:
    """Child environment with <root>/bin first on PATH, or None when there is no bin folder."""
    bin_dir = root / "bin"
    if not bin_dir.is_dir():
        return None
    env = dict(os.environ if base is None else base)
    key = next((k for k in env if k.upper() == "PATH"), "PATH")
    current = env.get(key, "")
    env[key] = str(bin_dir) + (os.pathsep + current if current else "")
    return env


def ready_url(port: int) -> str:
    return f"http://{HOST}:{port}{READY_PATH}"


def ui_url(port: int) -> str:
    return f"http://{HOST}:{port}{UI_PATH}"


def load_webview():
    """The pywebview module, or None when it (or its .NET bridge) can't load."""
    try:
        import webview
    except Exception:  # noqa: BLE001 - any import failure means "use the browser"
        return None
    return webview


class SingleInstance:
    """One running app per user, using a loopback-only control socket.

    The first launch listens on 127.0.0.1 (ephemeral port) and records the port
    and a random token in a small file in the per-user temp folder. A later
    launch reads that file, sends the token and "focus", and exits when the
    first instance answers "ok". A file left by a crashed run is detected
    (nobody answers) and replaced. Nothing is reachable off this machine.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(tempfile.gettempdir()) / INSTANCE_FILE
        self.token = secrets.token_hex(16)
        self.focus = None  # set to a callable once there is a window to bring forward
        self._server: socketserver.TCPServer | None = None

    def signal_existing(self, timeout: float = INSTANCE_TIMEOUT_S) -> bool:
        """True when a live first instance accepted the focus request."""
        try:
            info = json.loads(self.path.read_text(encoding="utf-8"))
            port, token = int(info["port"]), str(info["token"])
            with socket.create_connection((HOST, port), timeout=timeout) as conn:
                conn.settimeout(timeout)
                conn.sendall(f"{token} focus\n".encode())
                return conn.recv(16).strip() == b"ok"
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _listen(self) -> int:
        owner = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                with contextlib.suppress(Exception):  # a bad client must not kill the app
                    line = self.rfile.readline(256).decode("utf-8", "replace").strip()
                    token, _, command = line.partition(" ")
                    if not secrets.compare_digest(token, owner.token) or command != "focus":
                        return
                    self.wfile.write(b"ok\n")
                    callback = owner.focus
                    if callback is not None:
                        callback()

        server = socketserver.TCPServer((HOST, 0), Handler)
        server.timeout = 1.0
        self._server = server
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return int(server.server_address[1])

    def acquire(self) -> bool:
        """True when this process is now the only instance; False when one already runs."""
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self.signal_existing():
                    return False
                try:
                    self.path.unlink()  # stale: its owner is gone
                except OSError:
                    pass
                continue
            port = self._listen()
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"port": port, "token": self.token}, f)
            return True
        return False

    def release(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        try:
            self.path.unlink()
        except OSError:
            pass


def bring_forward(window) -> None:
    """Restore a minimised window and raise it above others (best effort)."""
    for step in (
        lambda: window.restore(),
        lambda: window.show(),
        lambda: setattr(window, "on_top", True),
        lambda: setattr(window, "on_top", False),
    ):
        with contextlib.suppress(Exception):  # not every pywebview backend has every call
            step()


def run_window(webview, url: str, proc, poll_s: float = 0.5, instance=None) -> None:
    """Show the UI in a desktop window; return when the window closes.

    A watcher thread closes the window if the server dies, so the caller can
    report the failure instead of leaving a dead window open.
    """
    settings = getattr(webview, "settings", None)
    # pywebview's settings is an ImmutableDict (a UserDict, not a dict): it
    # accepts existing keys but raises KeyError on new ones.
    if isinstance(settings, MutableMapping):
        try:
            settings["ALLOW_DOWNLOADS"] = True  # report "Download JSON"
        except (KeyError, TypeError):
            pass  # key unsupported by this pywebview; downloads stay off
    window = webview.create_window(
        WINDOW_TITLE,
        url,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=WINDOW_MIN_SIZE,
    )
    if instance is not None:
        instance.focus = lambda: bring_forward(window)
    closed = threading.Event()

    def watch() -> None:
        while not closed.wait(poll_s):
            if proc.poll() is not None:
                window.destroy()
                return

    try:
        webview.start(watch)
    finally:
        closed.set()


def tail(path: Path, lines: int = STDERR_TAIL_LINES) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.strip().splitlines()[-lines:])


def probe(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_until_ready(
    proc,
    url: str,
    timeout: float,
    log_path: Path,
    probe_fn=probe,
    sleep=time.sleep,
    clock=time.monotonic,
) -> None:
    deadline = clock() + timeout
    while True:
        code = proc.poll()
        if code is not None:
            detail = tail(log_path)
            hint = ""
            if "10048" in detail or "address already in use" in detail.lower():
                hint = " The port is already in use by another program."
            raise LauncherError(
                f"The server stopped during startup (exit code {code}).{hint}\n"
                + (f"Last server output:\n{detail}" if detail else "The server printed no output.")
            )
        if probe_fn(url):
            return
        if clock() >= deadline:
            detail = tail(log_path)
            raise LauncherError(
                f"The server did not become ready within {timeout:g} seconds ({url})."
                + (f"\nLast server output:\n{detail}" if detail else "")
            )
        sleep(POLL_INTERVAL_S)


def stop_process(proc, grace: float = STOP_GRACE_S) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _job_kill_on_close(proc) -> object | None:
    """Windows: tie the child to a job so it dies if the launcher is killed."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.OpenProcess.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)

        class Basic(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

        class Extended(ctypes.Structure):
            _fields_ = [
                ("Basic", Basic),
                ("Io", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        info = Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(
            wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            return None
        handle = k32.OpenProcess(0x1F0FFF, False, proc.pid)
        if not handle or not k32.AssignProcessToJobObject(
            wintypes.HANDLE(job), wintypes.HANDLE(handle)
        ):
            return None
        return job  # keep a reference; the OS closes it on exit and kills the child
    except Exception:  # noqa: BLE001 - best effort only
        return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Start AI Presentation Coach and open the UI.")
    p.add_argument("--port", type=int, default=0, help="Port to use (default: a free port).")
    p.add_argument("--root", type=Path, default=None, help="Install folder (default: auto-detect).")
    p.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_READY_TIMEOUT_S,
        help="Seconds to wait for the server to answer.",
    )
    p.add_argument(
        "--browser",
        action="store_true",
        help="Open the default browser instead of the desktop window.",
    )
    p.add_argument("--no-browser", action="store_true", help="Do not open any UI (server only).")
    p.add_argument(
        "--allow-multiple",
        action="store_true",
        help="Skip the single-instance check (for testing).",
    )
    p.add_argument("--dry-run", action="store_true", help="Print what would run and exit 0.")
    p.add_argument("--pause-on-error", action="store_true", help="Wait for Enter after an error.")
    return p.parse_args(argv)


def ui_mode(args: argparse.Namespace, webview) -> str:
    """"none", "browser" or "window"."""
    if args.no_browser:
        return "none"
    if args.browser or webview is None:
        return "browser"
    return "window"


def run(
    args: argparse.Namespace,
    out=print,
    webview_loader=load_webview,
    instance_factory=SingleInstance,
) -> int:
    root = args.root or install_root(Path(__file__))
    python = resolve_python(root)
    static_dir = resolve_static_dir(root)
    port = args.port or find_free_port()
    cmd = build_command(python, port, static_dir)
    env = build_env(root)
    webview = None if (args.no_browser or args.browser) else webview_loader()
    mode = ui_mode(args, webview)

    if args.dry_run:
        out(f"python:  {python}")
        out(f"command: {shlex.join(cmd[:2])} <server code> {port} {static_dir or ''}")
        out(f"path+:    {root / 'bin' if env is not None else '(none; no bin folder)'}")
        out(f"host:    {HOST}")
        out(f"port:    {port}")
        out(f"ready:   {ready_url(port)}")
        out(f"url:     {ui_url(port)}")
        out(f"ui:      {mode}")
        return 0

    if args.port and not port_is_free(port):
        raise LauncherError(
            f"Port {port} is already in use. Close the other program or choose another port."
        )

    instance = None if args.allow_multiple else instance_factory()
    if instance is not None and not instance.acquire():
        out("AI Presentation Coach is already running; brought it to the front.")
        return 0
    try:
        return _serve(args, out, webview, mode, python, cmd, env, port, instance)
    finally:
        if instance is not None:
            instance.release()


def _serve(args, out, webview, mode, python, cmd, env, port, instance) -> int:
    log_fd, log_name = tempfile.mkstemp(prefix="coach-server-", suffix=".log")
    log_path = Path(log_name)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        with os.fdopen(log_fd, "wb") as log:
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    creationflags=flags,
                    env=env,
                )
            except OSError as exc:
                raise LauncherError(f"Could not start the server ({python}): {exc}") from exc
        job = _job_kill_on_close(proc)  # noqa: F841 - held until return
        try:
            wait_until_ready(proc, ready_url(port), args.timeout, log_path)
            out(f"AI Presentation Coach is ready at {ui_url(port)}")
            if mode == "window":
                run_window(webview, ui_url(port), proc, instance=instance)
                if proc.poll() is None:
                    return 0  # the user closed the window
                raise LauncherError(
                    f"The server exited unexpectedly (code {proc.returncode}).\n{tail(log_path)}"
                )
            if mode == "browser":
                webbrowser.open(ui_url(port))
            if instance is not None and mode != "window":
                instance.focus = lambda: webbrowser.open(ui_url(port)) if mode == "browser" else None
            out("Close this window (or press Ctrl+C) to stop the server.")
            while proc.poll() is None:
                time.sleep(0.5)
            raise LauncherError(
                f"The server exited unexpectedly (code {proc.returncode}).\n{tail(log_path)}"
            )
        except KeyboardInterrupt:
            out("Stopping server...")
            return 0
        finally:
            stop_process(proc)
    finally:
        try:
            log_path.unlink()
        except OSError:
            pass


def line_buffer_output() -> None:
    """Flush each line even when stdout/stderr go to a file or pipe (not a TTY)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(line_buffering=True)
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    line_buffer_output()
    args = parse_args(argv)
    try:
        return run(args)
    except LauncherError as exc:
        print(f"AI Presentation Coach could not start.\n{exc}", file=sys.stderr)
        if args.pause_on_error and sys.stdin and sys.stdin.isatty():
            input("Press Enter to close...")
        return 1


if __name__ == "__main__":
    sys.exit(main())
