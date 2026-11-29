# Task Locks & Branch Workflow (GitHub Issues)

The shared to-do list is the open GitHub issues labelled `lock`. **The assignee is the lock:** no assignee means free, an assignee means taken. Nobody's PC can see anyone else's claims, so always check GitHub first.

## Branch & Release Flow

`self-<task>` (own PR) → `dev` (integration) → `main` (protected PR) → **GitHub Release** (BYOK `.exe` installer + app setup)

## Protocol (Every Contributor & Agent, Every Time)

1. **Before any work:** `git fetch` and `git status`; pull `dev` if you are behind.
2. **See what is free:** `gh issue list -R realelbowmacaroni/ai-presentation-coach -l lock -s open --json number,title,assignees`. Pick an issue with an empty `assignees` array. Never touch files owned by an issue someone else is assigned to.
3. **Claim it:** `gh issue edit <n> -R realelbowmacaroni/ai-presentation-coach --add-assignee @me`, then `gh issue comment <n> -R realelbowmacaroni/ai-presentation-coach --body "claimed"`.
4. **Re-check:** `gh issue view <n> -R realelbowmacaroni/ai-presentation-coach --json assignees,comments`. If someone else is also assigned, whoever commented `"claimed"` first keeps it; the other runs `gh issue edit <n> -R realelbowmacaroni/ai-presentation-coach --remove-assignee @me` and picks another issue.
5. **Work & PR to `dev`:** Branch `self-<short-task>` from the `Base:` named in the issue body (default `dev`). Complete any prerequisite steps listed in the issue (e.g., `model-finalize-first`), verify all checks pass, and open a PR into `dev` with `Closes #<n>` in its description.
6. **Promote & Release:** Once verified on `dev`, open a PR from `dev` into protected `main`. After merging to `main`, publish the GitHub Release (e.g., `v0.1.0-mvp`) attaching the Windows BYOK `.exe` installer and app setup artifacts.
7. **Stopping without finishing:** Comment what is done and what is left on the issue, then unassign yourself (`--remove-assignee @me`) so someone else can pick it up.

Install GitHub CLI first if needed: `winget install --id GitHub.cli` (Windows), `brew install gh` (macOS), or https://cli.github.com, then `gh auth login`.
