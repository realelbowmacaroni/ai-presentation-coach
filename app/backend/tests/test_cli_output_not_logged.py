"""A failing local CLI must not put its output (which can echo the transcript) in the log."""

import logging
import subprocess

import pytest

from coach.analyzers import llm_byok

SECRET = "today i want to talk about trees on the street"


def test_codex_failure_logs_no_cli_output(monkeypatch, caplog) -> None:
    monkeypatch.setattr(llm_byok.shutil, "which", lambda name: "codex")

    def fake_run(cmd, **kw):  # noqa: ANN001, ANN003
        return subprocess.CompletedProcess(cmd, 1, stdout=SECRET, stderr=f"user: {SECRET}\nerror")

    monkeypatch.setattr(llm_byok.subprocess, "run", fake_run)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(llm_byok.LLMError):
        llm_byok._run_codex_cli(SECRET, "", 5.0)
    assert "codex exited 1" in caplog.text
    assert SECRET not in caplog.text
