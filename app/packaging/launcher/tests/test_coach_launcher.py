import socket
import subprocess
import sys
import threading
from collections import UserDict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import coach_launcher as cl


class FakeProc:
    def __init__(self, code=None):
        self.code = code
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return self.code


def test_find_free_port_is_bindable_on_loopback():
    port = cl.find_free_port()
    assert 0 < port < 65536
    assert cl.port_is_free(port)


def test_port_in_use_detected():
    with socket.socket() as s:
        s.bind((cl.HOST, 0))
        s.listen()
        assert not cl.port_is_free(s.getsockname()[1])


def test_command_is_loopback_only():
    cmd = cl.build_command(Path("py.exe"), 1234, None)
    assert cmd[0] == "py.exe" and cmd[-2:] == ["1234", ""]
    assert "127.0.0.1" in cmd[2]
    assert "0.0.0.0" not in cmd[2]


def test_resolve_python_prefers_embedded(tmp_path):
    (tmp_path / "python").mkdir()
    exe = tmp_path / "python" / "python.exe"
    exe.write_text("")
    assert cl.resolve_python(tmp_path) == exe


def test_resolve_python_falls_back(tmp_path):
    assert cl.resolve_python(tmp_path, fallback="dev-python") == Path("dev-python")


def test_dry_run_output(tmp_path):
    lines = []
    args = cl.parse_args(["--dry-run", "--root", str(tmp_path), "--port", "4321"])
    assert cl.run(args, out=lines.append) == 0
    text = "\n".join(lines)
    assert "127.0.0.1" in text and "4321" in text and "/api/settings" in text


def test_readiness_timeout(tmp_path):
    t = [0.0]
    with pytest.raises(cl.LauncherError, match="did not become ready"):
        cl.wait_until_ready(
            FakeProc(),
            "http://x",
            2.0,
            tmp_path / "log",
            probe_fn=lambda u: False,
            sleep=lambda s: t.__setitem__(0, t[0] + s),
            clock=lambda: t[0],
        )


def test_early_exit_shows_stderr_tail(tmp_path):
    log = tmp_path / "log"
    log.write_text("boom\nOSError: [Errno 10048] address already in use\n")
    with pytest.raises(cl.LauncherError) as ei:
        cl.wait_until_ready(FakeProc(code=1), "http://x", 5, log, probe_fn=lambda u: False)
    msg = str(ei.value)
    assert "exit code 1" in msg and "already in use" in msg and "boom" in msg


def test_explicit_port_in_use_message(tmp_path):
    with socket.socket() as s:
        s.bind((cl.HOST, 0))
        s.listen()
        port = s.getsockname()[1]
        args = cl.parse_args(["--root", str(tmp_path), "--port", str(port)])
        with pytest.raises(cl.LauncherError, match="already in use"):
            cl.run(args, out=lambda m: None)


def test_ready_returns_when_probe_succeeds(tmp_path):
    cl.wait_until_ready(FakeProc(), "http://x", 5, tmp_path / "l", probe_fn=lambda u: True)


def test_stop_process_terminates_then_kills():
    class Stubborn(FakeProc):
        def wait(self, timeout=None):
            if not self.killed:
                raise subprocess.TimeoutExpired("x", timeout)

    p = Stubborn()
    cl.stop_process(p, grace=0)
    assert p.terminated and p.killed


def test_line_buffer_output_reconfigures_streams(monkeypatch):
    calls = []

    class Fake:
        def reconfigure(self, **kw):
            calls.append(kw)

    monkeypatch.setattr(sys, "stdout", Fake())
    monkeypatch.setattr(sys, "stderr", Fake())
    cl.line_buffer_output()
    assert calls == [{"line_buffering": True}] * 2


def test_line_buffer_output_tolerates_plain_streams(monkeypatch):
    monkeypatch.setattr(sys, "stdout", object())
    monkeypatch.setattr(sys, "stderr", object())
    cl.line_buffer_output()


def test_ready_line_visible_before_exit_when_stdout_is_a_file(tmp_path):
    import time

    here = str(Path(cl.__file__).parent)
    code = (
        f"import sys, time; sys.path.insert(0, {here!r}); import coach_launcher as c; "
        "c.line_buffer_output(); print('ready line'); time.sleep(30)"
    )
    out = tmp_path / "out.txt"
    with out.open("wb") as fh:
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=fh, stderr=fh)
        try:
            for _ in range(100):
                if b"ready line" in out.read_bytes():
                    break
                time.sleep(0.1)
            assert b"ready line" in out.read_bytes()
        finally:
            proc.kill()
            proc.wait()


def test_build_env_prepends_bin(tmp_path):
    (tmp_path / "bin").mkdir()
    env = cl.build_env(tmp_path, {"PATH": "X", "OTHER": "1"})
    assert env["PATH"] == str(tmp_path / "bin") + cl.os.pathsep + "X"
    assert env["OTHER"] == "1"


def test_build_env_none_without_bin(tmp_path):
    assert cl.build_env(tmp_path, {"PATH": "X"}) is None


def test_build_env_handles_empty_and_mixed_case_path(tmp_path):
    (tmp_path / "bin").mkdir()
    assert cl.build_env(tmp_path, {})["PATH"] == str(tmp_path / "bin")
    env = cl.build_env(tmp_path, {"Path": "X"})
    assert env["Path"].startswith(str(tmp_path / "bin")) and "PATH" not in env


def test_dry_run_shows_bin_path(tmp_path):
    (tmp_path / "bin").mkdir()
    lines = []
    cl.run(cl.parse_args(["--dry-run", "--root", str(tmp_path), "--port", "1"]), out=lines.append)
    assert str(tmp_path / "bin") in "\n".join(lines)


# --- desktop window (#141) ---


class FakeWindow:
    def __init__(self):
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


class FakeWebview:
    def __init__(self, on_start=None):
        self.settings = {"ALLOW_DOWNLOADS": False}
        self.created = None
        self.window = FakeWindow()
        self.on_start = on_start

    def create_window(self, title, url, **kw):
        self.created = (title, url, kw)
        return self.window

    def start(self, func=None):
        # Real pywebview runs func on a thread and blocks until the window closes.
        if self.on_start:
            self.on_start(self, func)


def test_ui_url_opens_start_page():
    assert cl.ui_url(4321) == "http://127.0.0.1:4321/"


def test_ui_mode_choices():
    a = cl.parse_args([])
    assert cl.ui_mode(a, FakeWebview()) == "window"
    assert cl.ui_mode(a, None) == "browser"
    assert cl.ui_mode(cl.parse_args(["--browser"]), FakeWebview()) == "browser"
    assert cl.ui_mode(cl.parse_args(["--no-browser"]), FakeWebview()) == "none"


def test_dry_run_reports_ui_mode(tmp_path):
    for argv, loader, mode in (
        ([], lambda: FakeWebview(), "window"),
        ([], lambda: None, "browser"),
        (["--browser"], lambda: FakeWebview(), "browser"),
    ):
        lines = []
        args = cl.parse_args(["--dry-run", "--root", str(tmp_path), *argv])
        assert cl.run(args, out=lines.append, webview_loader=loader) == 0
        assert f"ui:      {mode}" in lines


def test_browser_flag_skips_webview_import(tmp_path):
    def boom():
        raise AssertionError("webview must not load with --browser")

    args = cl.parse_args(["--dry-run", "--root", str(tmp_path), "--browser"])
    assert cl.run(args, out=lambda _l: None, webview_loader=boom) == 0


def test_run_window_creates_loopback_window_and_allows_downloads():
    wv = FakeWebview()
    cl.run_window(wv, cl.ui_url(4321), FakeProc(code=None))
    title, url, kw = wv.created
    assert title == cl.WINDOW_TITLE and url.startswith("http://127.0.0.1:4321/")
    assert kw["width"] and kw["min_size"]
    assert wv.settings["ALLOW_DOWNLOADS"] is True


class StrictSettings(UserDict):
    """Like pywebview's ImmutableDict: existing keys settable, new keys rejected."""

    def __init__(self, initial):
        super().__init__()
        self.data.update(initial)  # seed without going through __setitem__

    def __setitem__(self, key, value):
        if key not in self.data:
            raise KeyError(key)
        self.data[key] = value


def test_run_window_enables_downloads_on_userdict_settings():
    wv = FakeWebview()
    wv.settings = StrictSettings({"ALLOW_DOWNLOADS": False})
    cl.run_window(wv, cl.ui_url(4321), FakeProc(code=None))
    assert wv.settings["ALLOW_DOWNLOADS"] is True


def test_run_window_survives_settings_without_downloads_key():
    wv = FakeWebview()
    wv.settings = StrictSettings({})
    cl.run_window(wv, cl.ui_url(4321), FakeProc(code=None))
    assert wv.created is not None
    assert "ALLOW_DOWNLOADS" not in wv.settings


def test_run_window_closes_window_when_server_dies():
    import threading

    def start(wv, func):
        t = threading.Thread(target=func)
        t.start()
        t.join(timeout=5)

    wv = FakeWebview(on_start=start)
    cl.run_window(wv, cl.ui_url(4321), FakeProc(code=3), poll_s=0.01)
    assert wv.window.destroyed


def test_load_webview_returns_none_when_missing(monkeypatch):
    import builtins

    real = builtins.__import__

    def fake(name, *a, **kw):
        if name == "webview":
            raise ImportError("no webview")
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert cl.load_webview() is None


def test_server_code_passes_loopback_allowed_hosts_and_compiles():
    compile(cl.SERVER_CODE, "<server>", "exec")
    assert "from coach.api.app import create_app, LOOPBACK_HOSTS" in cl.SERVER_CODE
    assert "allowed_hosts=LOOPBACK_HOSTS" in cl.SERVER_CODE


# --- single instance (#323) ---


def test_first_instance_acquires_and_release_removes_file(tmp_path):
    inst = cl.SingleInstance(tmp_path / "inst.json")
    assert inst.acquire() is True
    assert (tmp_path / "inst.json").is_file()
    inst.release()
    assert not (tmp_path / "inst.json").exists()


def test_second_instance_focuses_first_and_does_not_acquire(tmp_path):
    path = tmp_path / "inst.json"
    first = cl.SingleInstance(path)
    focused = threading.Event()
    first.focus = focused.set
    assert first.acquire() is True
    try:
        second = cl.SingleInstance(path)
        assert second.acquire() is False
        assert focused.wait(timeout=5)
    finally:
        first.release()


def test_second_instance_before_window_exists_still_defers(tmp_path):
    path = tmp_path / "inst.json"
    first = cl.SingleInstance(path)
    assert first.acquire() is True
    try:
        assert cl.SingleInstance(path).acquire() is False
    finally:
        first.release()


def test_stale_file_is_replaced(tmp_path):
    path = tmp_path / "inst.json"
    port = cl.find_free_port()  # nobody listens here
    path.write_text(f'{{"port": {port}, "token": "x"}}', encoding="utf-8")
    inst = cl.SingleInstance(path)
    assert inst.acquire() is True
    inst.release()


def test_garbage_file_is_replaced(tmp_path):
    path = tmp_path / "inst.json"
    path.write_text("not json", encoding="utf-8")
    inst = cl.SingleInstance(path)
    assert inst.acquire() is True
    inst.release()


def test_wrong_token_is_rejected(tmp_path):
    import socket

    path = tmp_path / "inst.json"
    first = cl.SingleInstance(path)
    focused = threading.Event()
    first.focus = focused.set
    assert first.acquire() is True
    try:
        import json

        port = json.loads(path.read_text(encoding="utf-8"))["port"]
        with socket.create_connection((cl.HOST, port), timeout=2) as c:
            c.settimeout(2)
            c.sendall(b"wrong focus\n")
            assert c.recv(16) == b""
        assert not focused.is_set()
    finally:
        first.release()


def test_listener_is_loopback_only(tmp_path):
    first = cl.SingleInstance(tmp_path / "inst.json")
    assert first.acquire() is True
    try:
        assert first._server.server_address[0] == "127.0.0.1"
    finally:
        first.release()


def test_run_exits_cleanly_when_already_running(tmp_path):
    class Held:
        def acquire(self):
            return False

        def release(self):
            raise AssertionError("must not release an instance we never held")

    lines = []
    args = cl.parse_args(["--root", str(tmp_path)])
    code = cl.run(args, out=lines.append, webview_loader=lambda: None, instance_factory=Held)
    assert code == 0
    assert any("already running" in line for line in lines)


def test_run_window_wires_focus_to_bring_forward():
    class Win(FakeWindow):
        def __init__(self):
            super().__init__()
            self.calls = []
            self._top = False

        def restore(self):
            self.calls.append("restore")

        def show(self):
            self.calls.append("show")

        @property
        def on_top(self):
            return self._top

        @on_top.setter
        def on_top(self, v):
            self.calls.append(f"on_top={v}")

    wv = FakeWebview()
    wv.window = Win()
    inst = cl.SingleInstance(Path("unused"))
    cl.run_window(wv, cl.ui_url(4321), FakeProc(code=None), instance=inst)
    inst.focus()
    assert wv.window.calls == ["restore", "show", "on_top=True", "on_top=False"]


def test_bring_forward_survives_missing_methods():
    cl.bring_forward(object())
