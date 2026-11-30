# Repository Rules — AI Presentation Coach

All rules in this file are mandatory for every human contributor and agent working in this repository.

## 1. Product Identity & Hard Research Guardrails

- **Profile, Never a Composite Grade:** Never compute, store, or display a single overall presentation grade or composite score (`overall_score` must always remain `null` in UI payloads).
- **Research-First Two-Axis Gating (§3.2 & §3.6):**
  - Every metric carries **Axis 1 (Research Evidence Tier: `E1`–`E4`)** and **Axis 2 (Local Measurement Status: `M1`–`M3`)**.
  - Every detector starts at `M2` until local human-grounded validation (`V1`) passes and is stored alongside `pipeline_version` (§3.6 Rule 4).
  - **`M3` Hard Block:** Known unreliable detectors (e.g., stock Whisper or prompted Whisper for `S3` filler words — keeps only 2–10%) are strictly blocked and must never reach the UI.
- **UI Projection & Privacy Firewall:**
  - Before any payload reaches a UI or downstream consumer, strictly strip `shadow_ratings[]`, all `measurement_status == "M3"` events, hidden `B4` posture rows, and internal `D4` sync-helper arrays.
  - Always attach the context-aware `"What We Did Not Assess"` manifest.
- **Mandatory Wording (§3.7):**
  - Never display `"good"`, `"bad"`, or `"poor"` labels or numeric targets (`"aim for N WPM"`) on `E3`/`E4` metrics.
  - Pattern: report what happened → state research context & caveat → leave decision to the speaker (*"Whether it matters for your audience is your call."*).
  - Tag all LLM prose and HITL checklist outputs `"AI-written, unvalidated"` or `"AI-assisted, unvalidated"`.
  - Never claim the tool improves speaking or reduces fillers.
- **Hard Privacy & Ethics Prohibitions (§4.6):**
  - Default auto-delete raw uploaded/recorded video & audio after local feature extraction; retain only canonical §4.3 timestamped JSON events and isolated shadow ratings.
  - Support a **Metrics-Only (Zero 3rd-Party Egress)** mode that bypasses all external APIs and LLMs.
  - Strictly banned: face recognition, identity tracking, demographic inference, emotion inference, opaque LIWC scores, cross-user leaderboards, and committing raw recordings or `.env` files to Git.
- **Externalized Threshold Config (Decision D5):** Never hardcode behavioral thresholds or copy caveats in application logic — keep them in `app/config/thresholds.yaml` tracked by `config_hash`.
- **Interchangeable Model Slots (Decision D6):** Every ML/AI dependency must sit behind a strict slot interface contract (`Slot 0`, `Slot A+B`, `Slot C`, `Slot D`, `Slot E1`, `Slot E2`, `Slot F`, `Slot G`). Never lock core pipeline orchestration to a single vendor or library.

## 2. Public Repository Zero-Footprint Policy (STRICTLY MANDATORY)

This is a **public repository**. Never write, commit, or push ANY personal or machine digital footprint into tracked files, docs, comments, logs, or git commit metadata:

- **Strictly forbidden in all tracked files & commit history:**
  - Local filesystem paths (absolute OS user-home paths, drive-letter paths, or cloud-sync folder paths).
  - Local usernames, PC/host/machine names, or OS environment fingerprints.
  - Internal agent/IDE/tool directories or internal session/conversation UUIDs.
  - Personal or institutional email addresses, credentials, API keys, or tokens.
  - Any reference or link that does not belong directly inside this GitHub repository or public peer-reviewed/web sources.
- **Commit identity:** Use the repository's public GitHub noreply identity (`realelbowmacaroni <233537997+realelbowmacaroni@users.noreply.github.com>`) in repo-local git config.
- **Status file hygiene:** Keep `docs/status.md` strictly repo-relative (branch names only — never local worktree paths, machine names, or internal session IDs).
- **Pre-push audit:** Always scan staged files and git history for forbidden paths, emails, usernames, or session IDs before pushing.

## 3. Repository Layout & Documentation Source of Truth

- Root directories are kept clean:
  - `docs/` — Modular architecture diagrams (`architecture/system-flow.md`, `architecture/grading-and-data.md`), plagiarism-safe citations (`research/references.md`), MVP blockers & smoke-test video batch (`specs/blockers.md`, `specs/test-videos.md`), collab-lock workflow (`collaboration/LOCKS.md`), static snapshot of the interactive explorer (`architecture/interactive-explorer.html`), and `docs/status.md`.
  - `app/` — Placeholder pending architecture sign-off (planned layout: `backend/`, `frontend/`, `config/`, `eval/`, `packaging/`).
- **Markdown Single Source of Truth:** Treat the Markdown documentation (`README.md`, `docs/architecture/system-flow.md`, `docs/architecture/grading-and-data.md`, `docs/research/references.md`, `docs/specs/`, `docs/collaboration/LOCKS.md`) with GitHub-rendered Mermaid diagrams as the **single source of truth**.
- **Interactive Explorer Policy:** Keep `docs/architecture/interactive-explorer.html` (and `docs/index.html`) strictly as a **minimal-maintenance static snapshot**. Agents MUST NOT spend tokens updating, refactoring, or syncing `docs/architecture/interactive-explorer.html` unless the owner explicitly asks.
- **Newest Spec Wins (Spec-Drift Guard):** When the current Markdown spec disagrees with anything older (the original "Part 5 Prototype" spec, earlier commits, code, comments, fixtures, or an issue body), the current spec wins. Anything the current spec replaced was replaced on purpose. For example, typed slide times were dropped for zero manual timestamps because typing times made intake rigid.
  - Bring back part of an old spec only with a written reason in an issue that the owner approves, and update the Markdown spec in the same PR.
  - Before building, compare your issue with the current spec docs. If they disagree, or the spec is silent, stop and comment on the issue. Never fill the gap with old-spec behaviour or an invented one.
  - Deferred or research-gated work (anything in `docs/specs/blockers.md` Part 2, such as the `B2` precision audit or the Track B DTW validation) must not merge until that gate is cleared or the owner's sign-off is recorded on its issue.
  - Known mismatches are tracked in the pinned `spec-drift` issue (#152). Label any new one `spec-drift` and link it there.

## 4. UI & Accessibility Standards

- Never force `color-scheme: light` in dark mode; style all controls with native light/dark CSS tokens.
- Never show placeholder initials or raw IDs where a real profile image belongs.

## 5. Engineering, Git, Collab-Lock & Release Protocol

- **GitHub Issues Collab-Lock (`docs/collaboration/LOCKS.md`):** Before touching files for any task, check open `lock` issues on `realelbowmacaroni/ai-presentation-coach`, claim an unassigned issue (`--add-assignee @me` + `"claimed"` comment + re-check), and respect issue file ownership boundaries.
- **Branch & Release Pipeline:** `self-<task>` branches off `dev` → PR into `dev` (with `Closes #<n>`) → PR from `dev` into protected `main` → **GitHub Release** (BYOK `.exe` installer + app setup). Never push directly to `main` or `dev`; every change lands through a PR.
- **Never Force-Push or Rewrite Shared History:** Never run `git push --force`, `--force-with-lease`, `git push -f`, or `git push --delete` against `main`, `dev`, or another contributor's `self-*` branch, and never rebase/amend/reset commits that are already pushed to a shared branch. If a push is rejected, `git fetch` and merge (or open a PR); never "fix" it by forcing. Rejected pushes and blocked merges are the protection working, not something to route around.
- **Branch Protection (enforced on GitHub — see `docs/collaboration/LOCKS.md`):** Ruleset `protect-main-and-dev` blocks force-push and deletion on `main` and `dev` for everyone, admins included. `main` requires a PR with 1 approval (stale approvals dismissed) and resolved conversations; `dev` requires a PR (0 approvals) and resolved conversations. Never ask for, attempt, or script a bypass of these rules.
- **PR Gates into `dev` (strict):** Every PR into `dev` needs three green checks before it can merge: `backend` (backend CI), `frontend` (frontend CI) and `spec-gate`. `spec-gate` is a commit status posted by the owner's spec-review watcher. The watcher reads each PR against this file, the Markdown spec (`docs/architecture/`, `docs/specs/`, `docs/research/references.md`) and `app/config/thresholds.yaml`. It posts success when the change stays within the spec, and failure with a `needs-owner` label and a comment when the change deviates from it.
  - A flagged PR stays red until the repository owner adds the `owner-approved` label. Only the owner may add or remove `owner-approved` or `needs-owner`; agents never touch either label, even though agents may run under the owner's account. Doing so is a strike.
  - Fix a flagged PR by bringing it back within the spec, or by asking the owner on its issue (Newest Spec Wins). Never reword a PR description to talk the gate round.
  - A new commit on a PR resets its `spec-gate` status, and the watcher reviews it again.
- **Bite-sized tasks only:** claim a child `lock` issue, never a `tracker` issue. Touch only the files listed under that issue's "Owned files"; shared files (`pyproject.toml`, `schemas.py`, `slots.py`, the analyzer registry, `api/app.py`, `package.json`) belong to the contract owners and the integrator issue. Wait for every issue under "Depends on" to close (`blocked` label) before starting.
- **Handoffs:** Never commit or push session handoff files to GitHub.
- Never use `git stash` (use a `WIP:` commit if parking mid-task).
- Never read, print, or diff `.env` files or commit API keys/BYOK secrets.
- Run checks sequentially and verify raw passing output counts before committing or merging.
- Keep `docs/status.md` updated with real shell-computed timestamps (`Get-Date -Format "yyyy-MM-ddTHH:mm:ssK"` on PowerShell / `date -Iseconds` on bash).
