# Task Locks & Branch Workflow (GitHub Issues)

The shared to-do list is the open GitHub issues labelled `lock`. **The assignee is the lock:** no assignee means free, an assignee means taken. Nobody's PC can see anyone else's claims, so always check GitHub first.

## Branch & Release Flow

`self-<task>` (own PR) → `dev` (integration) → `main` (protected PR) → **GitHub Release** (BYOK `.exe` installer + app setup)

## Branch Protection (Enforced on GitHub)

| Branch | Direct push | Force-push / delete | PR required | Approvals | Conversations resolved |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `main` | No | **Blocked for everyone** (ruleset) | Yes | 1 (stale approvals dismissed) | Required |
| `dev` | No | **Blocked for everyone** (ruleset) | Yes | 0 | Required |
| `self-<task>` | Owner of the branch only | Never on a branch someone else uses | — | — | — |

- The `protect-main-and-dev` ruleset has **no bypass list**, so force-push and branch deletion fail even for repository admins.
- The repository owner may still merge `dev → main` without a second reviewer (admin bypass on reviews only). Everyone else needs 1 approval.
- No CI status checks are required yet; they will be added once `app/` has tests.

## Protocol (Every Contributor & Agent, Every Time)

1. **Before any work:** `git fetch` and `git status`; pull `dev` if you are behind.
2. **See what is free:** `gh issue list -R realelbowmacaroni/ai-presentation-coach -l lock -s open --json number,title,assignees`. Pick an issue with an empty `assignees` array. Never touch files owned by an issue someone else is assigned to.
3. **Claim it:** `gh issue edit <n> -R realelbowmacaroni/ai-presentation-coach --add-assignee @me`, then `gh issue comment <n> -R realelbowmacaroni/ai-presentation-coach --body "claimed"`.
4. **Re-check:** `gh issue view <n> -R realelbowmacaroni/ai-presentation-coach --json assignees,comments`. If someone else is also assigned, whoever commented `"claimed"` first keeps it; the other runs `gh issue edit <n> -R realelbowmacaroni/ai-presentation-coach --remove-assignee @me` and picks another issue.
5. **Work & PR to `dev`:** Branch `self-<short-task>` from the `Base:` named in the issue body (default `dev`). Complete any prerequisite steps listed in the issue (e.g., `model-finalize-first`), verify all checks pass, and open a PR into `dev` with `Closes #<n>` in its description.
6. **Promote & Release:** Once verified on `dev`, open a PR from `dev` into protected `main`. After merging to `main`, publish the GitHub Release (e.g., `v0.1.0-mvp`) attaching the Windows BYOK `.exe` installer and app setup artifacts.
7. **Stopping without finishing:** Comment what is done and what is left on the issue, then unassign yourself (`--remove-assignee @me`) so someone else can pick it up.
8. **Never force-push or rewrite shared history:** No `git push --force` / `-f` / `--force-with-lease` / `--delete` on `main`, `dev`, or anyone else's branch, and no rebasing, amending, or resetting commits that are already pushed there. If a push is rejected, `git fetch` and merge, then push normally or open a PR.

Install GitHub CLI first if needed: `winget install --id GitHub.cli` (Windows), `brew install gh` (macOS), or https://cli.github.com, then `gh auth login`.
