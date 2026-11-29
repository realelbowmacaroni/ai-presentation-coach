import socket
import subprocess
import sys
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
