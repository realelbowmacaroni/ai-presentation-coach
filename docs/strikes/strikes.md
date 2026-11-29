# Strikes & Anti-Patterns

Every contributor and agent reads this file before starting a task and avoids every anti-pattern listed here. Each entry says what went wrong, why it matters, and the rule that prevents it. Entries are repo-relative only (branch names and PR numbers; no local paths, machine names or session IDs).

## S-001 — Stale graphify graph (2026-11-29, lane `director-laptop`)

- **What happened:** The director "refreshed" the local graphify graph with `graphify . --update`. That command did not rewrite `graphify-out/graph.json`, so builders for #48, #47, #15, #16 and #49 queried a graph that lacked the newly merged packaging code (for example, no `copy_launcher` node from `app/packaging/bundle/bundle.py`). The gap was found when a builder reported an empty lookup.
- **Impact:** Builders fell back to reading files directly, so their lookups were less reliable. No merged code was affected: every PR was graded and its checks rerun before merge.
- **Rule:**
  - Refresh with `graphify update .` from the repository root.
  - Then confirm that the `graphify-out/graph.json` timestamp changed, and that a symbol from the latest merge resolves with `graphify explain "<Symbol>"`.
  - Do this before briefing builders and after every merge group.
  - A builder that gets "No node matching" for a symbol that exists on `dev` must report the stale graph rather than silently work around it.
