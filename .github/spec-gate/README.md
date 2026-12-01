# spec-gate

A single-pass watcher that posts the `spec-gate` commit status on every open PR into `dev`. See the "PR Gates into `dev`" bullet in `AGENTS.md` for the rules.

## What it does

Each run lists open, non-draft PRs into `dev` and, for each new head SHA:

1. Owner override: if the PR has the `owner-approved` label and the latest label event was by the owner, it posts success and skips the review.
2. Hard owner paths: if the PR touches `.github/`, `docs/architecture/`, `docs/specs/`, `docs/research/`, `docs/collaboration/`, `docs/strikes/`, `AGENTS.md`, `CLAUDE.md` or `README.md`, or any `.claude/` directory or `.mcp.json` file at any depth, it posts failure and flags `needs-owner` without calling Claude.
3. Otherwise it runs a read-only `claude -p` review of the diff against the spec (`review_prompt.md`). `pass` posts success. `needs-owner` posts failure, adds the `needs-owner` label and posts one comment per head SHA.
4. If Claude cannot run or returns unusable output, it posts `error` and tries again next pass. It never posts success on error.

A new commit changes the head SHA, so the status resets and the PR is reviewed again.

## Why the review runs restricted

`claude -p` skips the workspace trust prompt, and the review runs inside the PR's checkout. A PR could add `.claude/settings.json` (hooks) or `.mcp.json` and get commands run on the watcher machine. So the call passes `--restricted` (no command or code tools, user and project settings ignored) and `--strict-mcp-config` (no MCP servers from the checkout), alongside the read-only `Read,Grep,Glob` allow-list. Agent-config paths (`.claude/`, `.mcp.json`, at any depth) are also hard owner-only, so such a PR never reaches the review at all.

## The three required checks

A PR into `dev` needs `backend`, `frontend` and `spec-gate` green. Configure them as required status checks in the `dev` ruleset.

## Owner override

Only the owner (`--owner`, default `realelbowmacaroni`) can approve. Adding `owner-approved` makes the status green for the current head SHA. If anyone else added the label, or the owner removed it later, it is ignored and the status description says so. Because the check is by GitHub login, agents that run under the owner's account cannot be told apart from the owner; the rule against touching the label is in `AGENTS.md`.

## Setup on the server PC

1. Python 3.12 or newer (standard library only), `git`, `gh` and `claude` on `PATH`.
2. `gh auth login` as the owner (it needs to write commit statuses, labels and comments on the repo). Log in to the `claude` CLI, then run `claude -p "reply ok"` once on the server to confirm it is logged in.
3. Keep a checkout of `main` and pull it before every run.
4. Add a Task Scheduler entry that repeats every 5 minutes and runs, from that checkout:

   `python .github/spec-gate/spec_gate.py`

   (pull first, for example with a small wrapper script: `git pull --ff-only` then the command above).

State, the log (`spec-gate.log`), a lock file and the review clone live in `%LOCALAPPDATA%\spec-gate` (or `~/.local/state/spec-gate`). Override with `--state-dir` and `--clone-dir`. Try `--dry-run` first: it reads from GitHub but posts nothing.

Options: `--repo`, `--base`, `--owner`, `--model` (default `sonnet`), `--max-reviews` (default 3 per pass).

## Cost

An idle pass makes no Claude call. There is one review per new head SHA, and `--max-reviews` caps each pass; extra PRs wait for the next pass. If the Claude account hits its usage limit, the review errors, the status stays non-green and the PR cannot merge. That fails safe.
