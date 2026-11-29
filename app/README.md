# Application Workspace (`app/`)

> **Status: Pending Architecture Sign-Off** — No application code, configuration files, or tests have been built yet. Implementation begins only after architecture sign-off.

> **Navigation:** [README](../README.md) · [System Flow](../docs/architecture/system-flow.md) · [Grading & Data](../docs/architecture/grading-and-data.md) · [Research References](../docs/research/references.md) · [Blockers](../docs/specs/blockers.md) · [Test Videos](../docs/specs/test-videos.md) · [AGENTS](../AGENTS.md) · [Status](../docs/status.md)

---

## Read Before Building

1. **[System Flow & Model Slots](../docs/architecture/system-flow.md)** — Intake routing, Auto Framing Gate, 3-tier pipeline, and swappable `Slot 0`–`Slot G` contracts.
2. **[Grading, Testing & Privacy Firewall](../docs/architecture/grading-and-data.md)** — Two-axis gating, metric catalogue, MVP `M2` testing vs. Thesis `V1–V5`, and §4.3/§4.5 firewall rules.
3. **[Open Blockers](../docs/specs/blockers.md)** & **[Real-Speaker Test Videos](../docs/specs/test-videos.md)** — Active MVP gates (`TODO-05` verbatim ASR, `TODO-02` consent copy) and smoke-test corpus.

---

## Planned `app/` Layout

| Directory | Planned Responsibility |
| :--- | :--- |
| `app/config/` | Externalized thresholds, §3.7 caveats, and talk-setting presets (`thresholds.yaml`, tracked by `config_hash` — Decision D5). |
| `app/backend/` | FastAPI service, swappable slot interfaces (`Slot 0`–`Slot G`), canonical §4.3 event store (SQLite JSON → Postgres JSONB), §4.5 LLM validator, two-axis gating, and UI Privacy Firewall. |
| `app/frontend/` | Zero-friction upload & consent screen, Metrics-Only toggle, evidence-labeled report (`overall_score: null`), clickable timeline, Claim–Delivery overlay, and `"What We Did Not Assess"` manifest. |
| `app/eval/` | MVP real-speaker smoke-test harness and future Thesis/Capstone `V1–V5` validation suite. |
