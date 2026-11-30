"""Tests for spec_gate.py. GitHub, git and Claude are faked; nothing real is called."""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import spec_gate as sg

SHA = "a" * 40
OWNER = "realelbowmacaroni"


def envelope(obj) -> str:
    return json.dumps({"is_error": False, "result": obj if isinstance(obj, str) else json.dumps(obj)})


PASS = envelope({"verdict": "pass", "reasons": [], "spec_refs": []})
FLAG = envelope({"verdict": "needs-owner", "reasons": ["overall_score is not null"],
                 "spec_refs": ["AGENTS.md section 1"]})


class Env:
    """Fake gh and claude, installed into the module."""

    def __init__(self, monkeypatch, tmp_path, prs, files=None, events=None, claude=PASS):
        self.prs = prs
        self.files = files or ["app/backend/src/coach/x.py"]
        self.events = events or []
        self.claude_out = claude
        self.calls: list[list[str]] = []
        self.claude_calls = 0
        self.cfg = sg.Config("o/r", "dev", OWNER, tmp_path / "state", tmp_path / "state" / "repo",
                             "sonnet", False, 3)
        monkeypatch.setattr(sg, "run_gh", self.gh)
        monkeypatch.setattr(sg, "run_claude", self.claude)
        monkeypatch.setattr(sg, "review_checkout", self.checkout)

    def gh(self, args):
        self.calls.append(args)
        if args[:2] == ["pr", "list"]:
            return json.dumps(self.prs)
        if args[:2] == ["pr", "view"]:
            return json.dumps({"files": [{"path": p} for p in self.files]})
        if args[0] == "api" and "events" in args[-1]:
            return json.dumps(self.events)
        return ""

    def claude(self, prompt, cwd, model, add_dir=None):
        self.claude_calls += 1
        if isinstance(self.claude_out, Exception):
            raise self.claude_out
        return self.claude_out

    @contextlib.contextmanager
    def checkout(self, cfg, number, sha):
        yield cfg.state_dir, cfg.state_dir / "d.patch"

    def writes(self, kind):
        out = []
        for c in self.calls:
            if kind == "status" and c[:3] == ["api", "-X", "POST"]:
                out.append(next(a for a in c if a.startswith("state=")).split("=", 1)[1])
            if kind == "label" and c[:2] == ["pr", "edit"]:
                out.append(c)
            if kind == "comment" and c[:2] == ["pr", "comment"]:
                out.append(c)
        return out


def pr(number=1, sha=SHA, labels=(), draft=False):
    return {"number": number, "headRefOid": sha, "headRefName": "self-x", "isDraft": draft,
            "title": "t", "author": {"login": "a"}, "labels": [{"name": n} for n in labels]}


def run(env):
    return sg.run_pass(env.cfg)


def event(kind, login):
    return {"event": kind, "label": {"name": "owner-approved"}, "actor": {"login": login}}


def test_already_reviewed_sha_makes_no_claude_call(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()])
    run(env)
    assert env.claude_calls == 1
    run(env)
    assert env.claude_calls == 1
    assert env.writes("status") == ["pending", "success"]


def test_owner_label_by_owner_gives_success(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr(labels=["owner-approved"])], events=[event("labeled", OWNER)])
    run(env)
    assert env.writes("status") == ["success"]
    assert env.claude_calls == 0


def test_owner_label_by_someone_else_is_ignored(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr(labels=["owner-approved"])], events=[event("labeled", "intruder")])
    run(env)
    assert env.claude_calls == 1
    assert env.writes("status") == ["pending", "success"]
    desc = [a for c in env.calls if c[:3] == ["api", "-X", "POST"] for a in c if a.startswith("description=")]
    assert "ignored" in desc[-1]


def test_owner_label_removed_again_is_ignored(monkeypatch, tmp_path):
    ev = [event("labeled", OWNER), event("unlabeled", OWNER)]
    env = Env(monkeypatch, tmp_path, [pr(labels=["owner-approved"])], events=ev)
    run(env)
    assert env.claude_calls == 1


def test_hard_owner_path_needs_owner_without_claude(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()], files=["docs/specs/blockers.md"])
    run(env)
    assert env.claude_calls == 0
    assert env.writes("status") == ["failure"]
    assert len(env.writes("label")) == 1 and len(env.writes("comment")) == 1


@pytest.mark.parametrize("path,hard", [
    (".github/workflows/ci.yml", True), ("AGENTS.md", True), ("README.md", True),
    ("docs/strikes/strikes.md", True), ("docs/status.md", False),
    ("app/README.md", False), ("app/backend/a.py", False),
    (".claude/settings.json", True), ("app/.claude/settings.json", True),
    (".claude/hooks/x.sh", True), (".mcp.json", True), ("app/.mcp.json", True),
    ("app/backend/claude_notes.py", False),
])
def test_hard_owner_path_list(path, hard):
    assert sg.is_hard_owner_path(path) is hard


def test_pass_posts_success(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()])
    run(env)
    assert env.writes("status") == ["pending", "success"]
    assert env.writes("label") == [] and env.writes("comment") == []


def test_needs_owner_posts_failure_label_and_one_comment(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()], claude=FLAG)
    run(env)
    assert env.writes("status") == ["pending", "failure"]
    assert len(env.writes("label")) == 1 and len(env.writes("comment")) == 1
    run(env)  # same SHA: nothing more
    assert len(env.writes("comment")) == 1 and env.claude_calls == 1


def test_comment_is_not_repeated_after_label_removed_same_sha(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()], claude=FLAG)
    run(env)
    state = sg.load_state(env.cfg)
    state["1"]["verdict"] = "owner-approved"  # simulate owner approval then removal
    sg.save_state(env.cfg, state)
    run(env)
    assert len(env.writes("comment")) == 1


def test_pass_after_flag_removes_label(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()], claude=FLAG)
    run(env)
    env.prs = [pr(sha="b" * 40)]
    env.claude_out = PASS
    run(env)
    labels = env.writes("label")
    assert "--remove-label" in labels[-1]


@pytest.mark.parametrize("out", [
    "not json", envelope("no json here"), envelope({"verdict": "maybe"}),
    json.dumps({"is_error": True, "result": "usage limit reached"}),
    sg.GateError("timeout"),
])
def test_bad_claude_output_posts_error_and_leaves_state_unset(monkeypatch, tmp_path, out):
    env = Env(monkeypatch, tmp_path, [pr()], claude=out)
    run(env)
    assert env.writes("status") == ["pending", "error"]
    assert "1" not in sg.load_state(env.cfg)
    env.claude_out = PASS
    run(env)
    assert env.writes("status")[-1] == "success"


def test_dry_run_posts_nothing(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr(1), pr(2, "c" * 40)], claude=FLAG)
    env.cfg.dry_run = True
    run(env)
    assert env.writes("status") == [] and env.writes("label") == [] and env.writes("comment") == []
    assert not (env.cfg.state_dir / "state.json").exists()


def test_drafts_are_skipped(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr(draft=True)])
    run(env)
    assert env.claude_calls == 0 and env.writes("status") == []


def test_lock_blocks_second_run(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()])
    lock = sg.acquire_lock(env.cfg)
    assert lock is not None
    assert sg.acquire_lock(env.cfg) is None
    argv = ["--state-dir", str(env.cfg.state_dir)]
    assert sg.main(argv) == 0
    assert env.calls == []
    lock.unlink()
    assert sg.acquire_lock(env.cfg) is not None


def test_stale_lock_is_replaced(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr()])
    lock = sg.acquire_lock(env.cfg)
    old = lock.stat().st_mtime - sg.LOCK_STALE_SECONDS - 10
    import os
    os.utime(lock, (old, old))
    assert sg.acquire_lock(env.cfg) is not None


def test_max_reviews_cap(monkeypatch, tmp_path):
    env = Env(monkeypatch, tmp_path, [pr(i, f"{i:040d}") for i in range(1, 6)])
    env.cfg.max_reviews = 2
    run(env)
    assert env.claude_calls == 2
    run(env)
    assert env.claude_calls == 4


def test_parse_json_stream_handles_paginated_arrays():
    assert sg.parse_json_stream('[{"a":1}]\n[{"a":2}]') == [{"a": 1}, {"a": 2}]


def test_prompt_fills_placeholders():
    text = sg.build_prompt(7, "My {title}", "dev", Path("x.patch"))
    assert "{diff_path}" not in text and "#7" in text and "x.patch" in text


class FakeProc:
    def __init__(self, code, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def test_run_claude_nonzero_exit_reports_auth_reason(monkeypatch, tmp_path):
    out = json.dumps({"is_error": True, "terminal_reason": "api_error",
                      "result": "Failed to authenticate: OAuth session expired"})
    monkeypatch.setattr(sg.subprocess, "run", lambda *a, **k: FakeProc(1, out, "noise"))
    with pytest.raises(sg.GateError, match="Failed to authenticate"):
        sg.run_claude("p", tmp_path, "sonnet")


def test_run_claude_command_is_restricted(monkeypatch, tmp_path):
    seen = {}

    def fake_run(cmd, *a, **k):
        seen["cmd"] = cmd
        return FakeProc(0, json.dumps({"result": "{}"}))

    monkeypatch.setattr(sg.subprocess, "run", fake_run)
    sg.run_claude("p", tmp_path, "sonnet")
    cmd = seen["cmd"]
    assert "--restricted" in cmd and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--allowedTools") + 1] == "Read,Grep,Glob"


def test_run_claude_nonzero_exit_falls_back_to_stderr(monkeypatch, tmp_path):
    monkeypatch.setattr(sg.subprocess, "run", lambda *a, **k: FakeProc(1, "", "a\nboom happened\n"))
    with pytest.raises(sg.GateError, match="boom happened"):
        sg.run_claude("p", tmp_path, "sonnet")


def test_exit_zero_with_is_error_posts_error_and_leaves_state_unset(monkeypatch, tmp_path):
    out = json.dumps({"is_error": True, "result": "Failed to authenticate"})
    real_run_claude = sg.run_claude
    env = Env(monkeypatch, tmp_path, [pr()])
    monkeypatch.setattr(sg, "run_claude", real_run_claude)
    monkeypatch.setattr(sg.subprocess, "run", lambda *a, **k: FakeProc(0, out))
    run(env)
    assert env.writes("status") == ["pending", "error"]
    assert "1" not in sg.load_state(env.cfg)
