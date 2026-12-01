#!/usr/bin/env python3
"""spec-gate: single-pass spec reviewer for pull requests into `dev`.

One invocation lists the open PRs, reviews each new head SHA against the spec
with the `claude` CLI, and posts a `spec-gate` commit status through `gh`.
Run it every few minutes from a scheduler; see README.md.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

CONTEXT = "spec-gate"
OWNER_LABEL = "owner-approved"
NEEDS_OWNER_LABEL = "needs-owner"
LOCK_STALE_SECONDS = 3600
CLAUDE_TIMEOUT_SECONDS = 15 * 60
GH_TIMEOUT_SECONDS = 120
DIFF_LIMIT_BYTES = 200 * 1024

# Paths only the owner may change: the spec, the gates, the repo rules and agent config.
HARD_OWNER_PREFIXES = (
    ".github/",
    "docs/architecture/",
    "docs/specs/",
    "docs/research/",
    "docs/collaboration/",
    "docs/strikes/",
)
HARD_OWNER_FILES = ("AGENTS.md", "CLAUDE.md", "README.md")
# Agent config is matched at any depth (see is_hard_owner_path): a `.claude/` directory
# (settings, hooks) or a `.mcp.json` can make the review run attacker-chosen commands.
HARD_OWNER_AGENT_DIR = ".claude"
HARD_OWNER_AGENT_FILE = ".mcp.json"
HARD_OWNER_REASON = "changes the spec, the gates, the repo rules or agent config (`.claude/`, `.mcp.json`)"

PROMPT_PATH = Path(__file__).with_name("review_prompt.md")


class GateError(RuntimeError):
    """A gh, git or claude call failed or returned unusable output."""


@dataclass
class Config:
    repo: str
    base: str
    owner: str
    state_dir: Path
    clone_dir: Path
    model: str
    dry_run: bool
    max_reviews: int


# --------------------------------------------------------------------------
# External calls (tests replace run_gh, run_claude and review_checkout)
# --------------------------------------------------------------------------

def _tool(name: str) -> str:
    return shutil.which(name) or name


def run_gh(args: list[str]) -> str:
    try:
        proc = subprocess.run(
            [_tool("gh"), *args], check=False, capture_output=True, text=True,
            encoding="utf-8", timeout=GH_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError(f"gh failed: {type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise GateError(f"gh {' '.join(args[:2])} exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return proc.stdout


def run_git(args: list[str], cwd: Path | None = None) -> str:
    try:
        proc = subprocess.run(
            [_tool("git"), *args], check=False, capture_output=True, text=True, encoding="utf-8",
            errors="replace", cwd=cwd, timeout=GH_TIMEOUT_SECONDS * 3,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError(f"git failed: {type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise GateError(f"git {args[0]} exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return proc.stdout


def run_claude(prompt: str, cwd: Path, model: str, add_dir: Path | None = None) -> str:
    cmd = [
        _tool("claude"), "-p", "--model", model, "--output-format", "json",
        # --restricted drops command/code tools and ignores user/project settings;
        # --strict-mcp-config ignores .mcp.json and other MCP configs from the PR checkout.
        "--restricted", "--strict-mcp-config",
        "--allowedTools", "Read,Grep,Glob",
        "--disallowedTools", "Bash,Edit,Write,WebFetch,WebSearch",
    ]
    if add_dir is not None:
        cmd += ["--add-dir", str(add_dir)]
    try:
        proc = subprocess.run(
            cmd, input=prompt, check=False, capture_output=True, text=True, encoding="utf-8",
            cwd=cwd, timeout=CLAUDE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError(f"claude failed: {type(exc).__name__}") from exc
    reason = _claude_reason(proc.stdout, proc.stderr)
    if proc.returncode != 0:
        raise GateError(f"claude exited {proc.returncode}: {reason}")
    if reason.startswith("is_error: "):
        raise GateError(f"claude reported an error: {reason[10:]}")
    return proc.stdout


def _claude_reason(stdout: str, stderr: str) -> str:
    """Short failure reason: the envelope result if it parses, else the last stderr line."""
    try:
        outer = json.loads(stdout)
    except ValueError:
        outer = None
    if isinstance(outer, dict):
        text = " ".join(str(outer.get("result") or outer.get("terminal_reason") or "").split())[:200]
        if outer.get("is_error"):
            return "is_error: " + (text or "unknown error")
        if text:
            return text[:200]
    lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
    return lines[-1][:200] if lines else "no output"


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


def log(cfg: Config, message: str) -> None:
    line = f"{now_iso()} {message}"
    print(line)
    try:
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        with (cfg.state_dir / "spec-gate.log").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def default_state_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "spec-gate"
    return Path.home() / ".local" / "state" / "spec-gate"


def parse_json_stream(text: str) -> list:
    """Parse one JSON document, or several concatenated ones (gh --paginate)."""
    decoder = json.JSONDecoder()
    items: list = []
    pos, text = 0, text.strip()
    while pos < len(text):
        value, end = decoder.raw_decode(text, pos)
        if isinstance(value, list):
            items.extend(value)
        else:
            items.append(value)
        pos = end
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return items


def short(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def is_hard_owner_path(path: str) -> bool:
    if path in HARD_OWNER_FILES or path.startswith(HARD_OWNER_PREFIXES):
        return True
    parts = path.lower().replace("\\", "/").split("/")
    return HARD_OWNER_AGENT_DIR in parts[:-1] or parts[-1] == HARD_OWNER_AGENT_FILE


# --------------------------------------------------------------------------
# State and lock
# --------------------------------------------------------------------------

def load_state(cfg: Config) -> dict:
    try:
        data = json.loads((cfg.state_dir / "state.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(cfg: Config, state: dict) -> None:
    if cfg.dry_run:
        return
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    tmp = cfg.state_dir / "state.json.tmp"
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, cfg.state_dir / "state.json")


def acquire_lock(cfg: Config) -> Path | None:
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    lock = cfg.state_dir / "spec-gate.lock"
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
                    lock.unlink()
                    continue
            except OSError:
                pass
            return None
        with os.fdopen(fd, "w") as fh:
            fh.write(str(os.getpid()))
        return lock
    return None


# --------------------------------------------------------------------------
# GitHub writes (all go through here so --dry-run can suppress them)
# --------------------------------------------------------------------------

def post_status(cfg: Config, sha: str, state: str, description: str) -> None:
    description = short(description)
    if cfg.dry_run:
        log(cfg, f"[dry-run] status {state} on {sha[:8]}: {description}")
        return
    run_gh([
        "api", "-X", "POST", f"repos/{cfg.repo}/statuses/{sha}",
        "-f", f"state={state}", "-f", f"context={CONTEXT}", "-f", f"description={description}",
    ])
    log(cfg, f"status {state} on {sha[:8]}: {description}")


def set_label(cfg: Config, number: int, label: str, add: bool) -> None:
    verb = "add" if add else "remove"
    if cfg.dry_run:
        log(cfg, f"[dry-run] {verb} label {label} on #{number}")
        return
    try:
        run_gh(["pr", "edit", str(number), "-R", cfg.repo, f"--{verb}-label", label])
        log(cfg, f"{verb} label {label} on #{number}")
    except GateError as exc:
        log(cfg, f"label {verb} {label} on #{number} failed: {exc}")


def post_comment(cfg: Config, number: int, body: str) -> None:
    if cfg.dry_run:
        log(cfg, f"[dry-run] comment on #{number}:\n{body}")
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "comment.md"
        path.write_text(body, encoding="utf-8")
        run_gh(["pr", "comment", str(number), "-R", cfg.repo, "-F", str(path)])
    log(cfg, f"comment posted on #{number}")


def build_comment(sha: str, reasons: list[str], spec_refs: list[str]) -> str:
    lines = [
        f"**spec-gate: needs owner review** (head `{sha[:8]}`)",
        "",
        "This change may deviate from the spec or the repo rules:",
        "",
        *[f"- {r}" for r in reasons],
    ]
    if spec_refs:
        lines += ["", "Spec references:", "", *[f"- {r}" for r in spec_refs]]
    lines += [
        "",
        (
            f"The `{CONTEXT}` check stays red until the repository owner adds the "
            f"`{OWNER_LABEL}` label, or the change is brought back within the spec "
            "(a new commit is reviewed again)."
        ),
        "",
        "_AI-written, unvalidated automated review. It can be wrong in either direction._",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Owner override
# --------------------------------------------------------------------------

def owner_label_state(cfg: Config, number: int) -> bool:
    """True when the latest owner-approved event is a `labeled` by the owner."""
    out = run_gh(["api", "--paginate", f"repos/{cfg.repo}/issues/{number}/events"])
    last = None
    for event in parse_json_stream(out):
        if not isinstance(event, dict):
            continue
        label = (event.get("label") or {}).get("name")
        if label == OWNER_LABEL and event.get("event") in ("labeled", "unlabeled"):
            last = event
    if last is None or last.get("event") != "labeled":
        return False
    return (last.get("actor") or {}).get("login", "").lower() == cfg.owner.lower()


# --------------------------------------------------------------------------
# Review
# --------------------------------------------------------------------------

@contextlib.contextmanager
def review_checkout(cfg: Config, number: int, sha: str):
    """Yield (worktree, diff_path) for the PR head; the worktree is removed after."""
    clone = cfg.clone_dir
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        run_git(["clone", "--quiet", f"https://github.com/{cfg.repo}.git", str(clone)])
    pr_ref = f"refs/spec-gate/pr-{number}"
    run_git([
        "fetch", "--quiet", "origin",
        f"+refs/heads/{cfg.base}:refs/remotes/origin/{cfg.base}", f"+refs/pull/{number}/head:{pr_ref}",
    ], cwd=clone)
    fetched = run_git(["rev-parse", pr_ref], cwd=clone).strip()
    if fetched != sha:
        raise GateError("PR head moved during fetch")
    diff = run_git(["diff", f"origin/{cfg.base}...{pr_ref}"], cwd=clone)
    data = diff.encode("utf-8", errors="replace")
    if len(data) > DIFF_LIMIT_BYTES:
        data = data[:DIFF_LIMIT_BYTES] + (
            b"\n\n[spec-gate: diff truncated at 200 KB; read the changed files in the checkout]\n"
        )
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    diff_path = cfg.state_dir / f"diff-{number}.patch"
    diff_path.write_bytes(data)
    worktree = cfg.state_dir / f"wt-{number}"
    if worktree.exists():
        shutil.rmtree(worktree, ignore_errors=True)
        run_git(["worktree", "prune"], cwd=clone)
    run_git(["worktree", "add", "--detach", "--quiet", str(worktree), pr_ref], cwd=clone)
    try:
        yield worktree, diff_path
    finally:
        with contextlib.suppress(GateError):
            run_git(["worktree", "remove", "--force", str(worktree)], cwd=clone)
        shutil.rmtree(worktree, ignore_errors=True)
        with contextlib.suppress(OSError):
            diff_path.unlink()


def build_prompt(number: int, title: str, base: str, diff_path: Path) -> str:
    text = PROMPT_PATH.read_text(encoding="utf-8")
    for key, value in (
        ("{diff_path}", str(diff_path)), ("{pr_number}", str(number)),
        ("{title}", title), ("{base}", base),
    ):
        text = text.replace(key, value)
    return text


def parse_verdict(envelope: str) -> dict:
    """Extract and validate the verdict object from claude's JSON envelope."""
    try:
        outer = json.loads(envelope)
    except ValueError as exc:
        raise GateError("claude output is not JSON") from exc
    if not isinstance(outer, dict) or outer.get("is_error") or not isinstance(outer.get("result"), str):
        reason = " ".join(str(outer.get("result", ""))[:200].split()) if isinstance(outer, dict) else ""
        raise GateError(f"claude returned an error or no result: {reason}")
    text = outer["result"].strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        verdict = json.loads(text)
    except ValueError as exc:
        raise GateError("claude result is not a single JSON object") from exc
    if not isinstance(verdict, dict) or verdict.get("verdict") not in ("pass", "needs-owner"):
        raise GateError("claude verdict missing or invalid")
    for key in ("reasons", "spec_refs"):
        value = verdict.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise GateError(f"claude {key} is not a list of strings")
        verdict[key] = value
    if verdict["verdict"] == "needs-owner" and not verdict["reasons"]:
        verdict["reasons"] = ["The reviewer flagged this change without giving a reason."]
    return verdict


# --------------------------------------------------------------------------
# One PR
# --------------------------------------------------------------------------

def record(state: dict, number: int, sha: str, verdict: str, **extra) -> None:
    entry = state.get(str(number), {})
    entry = {k: v for k, v in entry.items() if k in ("commented_sha", "labeled")}
    entry.update(sha=sha, verdict=verdict, posted_at=now_iso(), **extra)
    state[str(number)] = entry


def flag_needs_owner(cfg: Config, state: dict, number: int, sha: str, reasons: list[str],
                     spec_refs: list[str], note: str) -> None:
    desc = f"Needs owner review: {reasons[0]}" if reasons else "Needs owner review"
    post_status(cfg, sha, "failure", short(desc, 140 - len(note)) + note)
    entry = state.get(str(number), {})
    set_label(cfg, number, NEEDS_OWNER_LABEL, add=True)
    if entry.get("commented_sha") != sha:
        post_comment(cfg, number, build_comment(sha, reasons, spec_refs))
        entry["commented_sha"] = sha
    entry["labeled"] = True
    state[str(number)] = entry
    record(state, number, sha, "needs-owner")


def process_pr(cfg: Config, state: dict, pr: dict, budget: list[int]) -> None:
    number, sha = pr["number"], pr["headRefOid"]
    labels = {lab["name"] for lab in pr.get("labels", [])}
    entry = state.get(str(number), {})
    same_sha = entry.get("sha") == sha

    owner_ok, note = False, ""
    if OWNER_LABEL in labels:
        owner_ok = owner_label_state(cfg, number)
        if not owner_ok:
            note = f" ({OWNER_LABEL} not added by owner: ignored)"

    if owner_ok:
        if same_sha and entry.get("verdict") == "owner-approved":
            return
        post_status(cfg, sha, "success", "Owner approved (owner-approved label)")
        record(state, number, sha, "owner-approved")
        return

    if same_sha and entry.get("verdict") in ("pass", "needs-owner"):
        return  # already reviewed this SHA: no Claude call

    files = [f["path"] for f in json.loads(run_gh(
        ["pr", "view", str(number), "-R", cfg.repo, "--json", "files"])).get("files", [])]
    if any(is_hard_owner_path(p) for p in files):
        flag_needs_owner(cfg, state, number, sha, [f"This PR {HARD_OWNER_REASON}."], [], note)
        return

    if budget[0] <= 0:
        log(cfg, f"#{number}: skipped, --max-reviews cap reached")
        return
    budget[0] -= 1

    post_status(cfg, sha, "pending", "Spec review running")
    try:
        with review_checkout(cfg, number, sha) as (worktree, diff_path):
            prompt = build_prompt(number, pr.get("title", ""), cfg.base, diff_path)
            verdict = parse_verdict(run_claude(prompt, worktree, cfg.model, add_dir=cfg.state_dir))
    except GateError as exc:
        # State for this SHA stays unset, so the next pass retries.
        log(cfg, f"#{number}: review failed: {exc}")
        post_status(cfg, sha, "error", "Spec review could not run; retrying next pass")
        return

    if verdict["verdict"] == "pass":
        post_status(cfg, sha, "success", "Within spec (automated review)" + note)
        if entry.get("labeled"):
            set_label(cfg, number, NEEDS_OWNER_LABEL, add=False)
            entry["labeled"] = False
            state[str(number)] = entry
        record(state, number, sha, "pass")
    else:
        flag_needs_owner(cfg, state, number, sha, verdict["reasons"], verdict["spec_refs"], note)


# --------------------------------------------------------------------------
# Pass and CLI
# --------------------------------------------------------------------------

def run_pass(cfg: Config) -> int:
    state = load_state(cfg)
    out = run_gh([
        "pr", "list", "-R", cfg.repo, "--base", cfg.base, "--state", "open", "--json",
        "number,headRefOid,headRefName,labels,isDraft,title,author", "--limit", "100",
    ])
    prs = json.loads(out)
    budget = [cfg.max_reviews]
    for pr in prs:
        if pr.get("isDraft"):
            continue
        try:
            process_pr(cfg, state, pr, budget)
        except (GateError, ValueError, KeyError) as exc:
            log(cfg, f"#{pr.get('number')}: failed: {type(exc).__name__}: {exc}")
        save_state(cfg, state)
    open_numbers = {str(p["number"]) for p in prs}
    for key in [k for k in state if k not in open_numbers]:
        del state[key]
    save_state(cfg, state)
    return 0


def parse_args(argv: list[str] | None) -> Config:
    p = argparse.ArgumentParser(description="Single-pass spec-gate watcher for PRs into dev.")
    p.add_argument("--repo", default=os.environ.get("SPEC_GATE_REPO", "realelbowmacaroni/ai-presentation-coach"))
    p.add_argument("--base", default="dev")
    p.add_argument("--owner", default="realelbowmacaroni",
                   help="the only GitHub login whose owner-approved label counts")
    p.add_argument("--state-dir", type=Path, default=None,
                   help="default: %%LOCALAPPDATA%%\\spec-gate on Windows, ~/.local/state/spec-gate elsewhere")
    p.add_argument("--clone-dir", type=Path, default=None, help="default: <state-dir>/repo")
    p.add_argument("--model", default="sonnet")
    p.add_argument("--dry-run", action="store_true", help="print what would be posted; post nothing")
    p.add_argument("--max-reviews", type=int, default=3, help="Claude reviews per pass (cost cap)")
    a = p.parse_args(argv)
    state_dir = a.state_dir or default_state_dir()
    return Config(a.repo, a.base, a.owner, state_dir, a.clone_dir or state_dir / "repo",
                  a.model, a.dry_run, a.max_reviews)


def main(argv: list[str] | None = None) -> int:
    cfg = parse_args(argv)
    lock = acquire_lock(cfg)
    if lock is None:
        print("another spec-gate run holds the lock; exiting")
        return 0
    try:
        return run_pass(cfg)
    except (GateError, ValueError) as exc:
        log(cfg, f"pass failed: {exc}")
        return 1
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


if __name__ == "__main__":
    sys.exit(main())
