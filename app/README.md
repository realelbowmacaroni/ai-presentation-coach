# Application Workspace (`app/`)

> **Status: Pending Architecture Sign-Off** — No application code, configuration files, or automated tests have been built yet. Implementation inside `app/` will begin only after the architecture specification is signed off and the blocking P0 gates are reviewed.

> **Navigation:** [Project README](../README.md) · [Architecture Diagrams](../docs/architecture/diagrams.md) · [Interactive 4-Tab Explorer](../docs/architecture/interactive-explorer.html) · [Specs Index](../docs/specs/README.md) · [P0 Blockers](../docs/specs/p0-blockers.md) · [Repo Rules](../AGENTS.md) · [Repo Status](../docs/status.md)

---

## Review Before Sign-Off

Before writing application code, review the audited architecture and open governance gates:

1. **[docs/architecture/diagrams.md](../docs/architecture/diagrams.md)** — All 6 audited Mermaid diagrams (zero-friction intake, 3-tier simplified topology, generalized pluggable model slots `Slot 0`–`Slot G`, research-backed two-axis gating & full metric catalogue, `V1–V5` offline validation loop, and §4.3/§4.5 data-boundary flow).
2. **[docs/architecture/interactive-explorer.html](../docs/architecture/interactive-explorer.html)** — Zero-build 4-tab interactive simulator for inspecting intake routing, privacy boundaries, two-axis gating, and the UI Projection Firewall.
3. **[docs/specs/p0-blockers.md](../docs/specs/p0-blockers.md)** — Blocking P0 legal, engineering, privacy, and instructor governance gates (`TODO-05` verbatim ASR, `TODO-01` rubric clearance, `TODO-02` consent & retention copy, `TODO-03`/`TODO-04` instructor promotion & `M2` display gates).

---

## Proposed `app/` Structure (Planned — Pending Architecture Sign-Off)

Once signed off, `app/` will map cleanly from the **Tier 1 single-service Core MVP** to **Full v1.0 scale-out** without changing canonical §4.3 schemas or slot I/O contracts:

| Planned Directory | Intended Responsibility |
| :--- | :--- |
| `app/config/` | Externalized behavioral threshold hypotheses, §3.7 research caveats, and talk-setting presets (`thresholds.yaml`, tracked per run via `config_hash` — Decision D5). |
| `app/backend/` | FastAPI orchestration service, interchangeable model slot interfaces (`Slot 0`, `Slot A+B`, `Slot C`, `Slot D`, `Slot E1`, `Slot E2`, `Slot F`, `Slot G`), canonical §4.3 event store (SQLite JSON → Postgres JSONB), §4.5 strict LLM contract validator, two-axis gating engine, UI Projection & Privacy Firewall, and contract test suite. |
| `app/frontend/` | Zero-friction media/PDF intake, explicit consent & Metrics-Only toggle, evidence-labeled practice profile (`overall_score: null`), clickable video timeline, Claim–Delivery Co-Occurrence overlay, and context-aware `"What We Did Not Assess"` manifest. |
| `app/eval/` | Offline human-grounded validation harness (`V1–V5`) reporting dual `ICC(2,k)` + quadratic-weighted $\kappa$, separate expert vs non-expert agreement, and accent/group bias audits (`TODO-05`, `TODO-08`, `TODO-09`, `TODO-17`). |
