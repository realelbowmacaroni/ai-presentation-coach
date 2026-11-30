# Application Workspace (`app/`)

> **Status: Pre-release.** Phase 1 MVP code exists on the `dev-phase-1` branch and is not yet on `main`.

> **Navigation:** [README](../README.md) · [System Flow](../docs/architecture/system-flow.md) · [Grading & Data](../docs/architecture/grading-and-data.md) · [Research References](../docs/research/references.md) · [Blockers](../docs/specs/blockers.md) · [Test Videos](../docs/specs/test-videos.md) · [AGENTS](../AGENTS.md) · [Status](../docs/status.md)

---

## Read Before Building

1. **[System Flow & Model Slots](../docs/architecture/system-flow.md)** — Intake routing, Auto Framing Gate, 3-tier pipeline, and swappable `Slot 0`–`Slot G` contracts.
2. **[Grading, Testing & Privacy Firewall](../docs/architecture/grading-and-data.md)** — Two-axis gating, metric catalogue, MVP `M2` testing vs. Thesis `V1–V5`, and §4.3/§4.5 firewall rules.
3. **[Open Blockers](../docs/specs/blockers.md)** & **[Real-Speaker Test Videos](../docs/specs/test-videos.md)** — Active MVP gates (`TODO-05` verbatim ASR, `TODO-02` consent copy) and smoke-test corpus.

---

## `app/` Layout (Phase 1, `dev-phase-1` branch)

| Directory | Responsibility |
| :--- | :--- |
| `app/config/` | Externalized thresholds and caveats (`thresholds.yaml`, tracked by `config_hash`, Decision D5) and the model manifest (`models.yaml`). |
| `app/backend/` | FastAPI service with swappable slot interfaces, canonical event store, two-axis gating, and the UI Privacy Firewall. |
| `app/frontend/` | Next.js static-export frontend: upload and consent, Metrics-Only toggle, evidence-labeled report (`overall_score: null`), and the `"What We Did Not Assess"` manifest. |
| `app/eval/` | Smoke-test harness (`smoke.py`) and results folder. |
| `app/packaging/` | Launcher, bundle, installer, and model installer scripts, plus release notes. |
