# Specifications & Contracts Index

> **Navigation:** [Project README](../../README.md) · [Architecture Diagrams](../architecture/diagrams.md) · [Interactive 4-Tab Explorer](../architecture/interactive-explorer.html) · [Docs Hub](../index.html) · [P0 Blockers](./p0-blockers.md) · [App Placeholder](../../app/README.md) · [Repo Status](../status.md)

This directory indexes the normative architecture specifications, open release blockers, and planned implementation contracts governing **AI Presentation Coach** while architecture sign-off is pending.

---

## Specification Map

| Document / Artifact | Purpose | Governing Sections |
| :--- | :--- | :--- |
| [p0-blockers.md](./p0-blockers.md) | Actionable tracker for blocking P0 engineering, legal, privacy, and instructor governance gates (`TODO-05`, `TODO-01`, `TODO-02`, `TODO-03`, `TODO-04`) plus P1–P2 validation backlog (`TODO-06`–`TODO-20`). | Part 5, §3.6, §4.6, §5 |
| [../architecture/diagrams.md](../architecture/diagrams.md) | Full audited architecture documentation with 6 Mermaid diagrams (zero-friction intake, 3-tier topology, pluggable model slots, two-axis gating & 3-tier metric catalogue, `V1–V5` validation loop, and §4.3/§4.5 data-boundary flow). | §3.1–§3.7, §4.3–§4.6, §5 |
| [../architecture/interactive-explorer.html](../architecture/interactive-explorer.html) | Standalone zero-build 4-tab interactive simulator for inspecting intake routing, slot boundaries, two-axis gating, and the UI Projection Firewall (also linked from [../index.html](../index.html)). | Interactive Spec Companion |
| [../../AGENTS.md](../../AGENTS.md) | Mandatory repository guardrails for every human contributor and coding agent. | Global Repo Policy |
| [../../app/README.md](../../app/README.md) | Application workspace placeholder (**Status: Pending Architecture Sign-Off**) outlining the planned `config/`, `backend/`, `frontend/`, and `eval/` structure. | Implementation Roadmap |

### Planned Implementation Contracts (Pending Architecture Sign-Off)

These code artifacts are defined in the specification and will be implemented inside `app/` once the architecture is signed off:

| Planned Path | Intended Contract | Governing Sections |
| :--- | :--- | :--- |
| `app/config/thresholds.yaml` *(planned)* | Externalized behavioral threshold hypotheses, §3.7 research caveats, and talk-setting presets (`Class`, `Pitch`, `Lab-Research`, `Other`), versioned per run via `config_hash`. | Decision D5, §3.7, `TODO-07` |
| `app/backend/src/coach/schemas.py` *(planned)* | Canonical §4.3 event payload schema, §4.5 strict LLM input/output contract, HITL binary checklist records, and UI Projection Firewall strip rules. | §4.3, §4.5, §3.6 |

---

## Core Non-Negotiable Contracts

1. **Profile, Never a Composite Grade (Decision D2):** `overall_score` is always `null` in UI payloads. Holistic human reliability on public speaking is only `.63` (ETS RR-15-36 Table 5), so the system emits an evidence-labeled practice profile instead of a single grade.
2. **Two-Axis Gating (§3.2 & §3.6):** Every metric carries **Axis 1 (`E1`–`E4` Research Evidence Tier)** and **Axis 2 (`M1`–`M3` Local Measurement Status)**. All v1.0 detectors start at `M2`; `V1` validation results are bound to `pipeline_version` (§3.6 Rule 4); known unreliable detectors (e.g., stock or prompted Whisper for `S3` fillers) are permanently hard-blocked as **`M3`**.
3. **UI Projection & Privacy Firewall:** Before any payload reaches the UI or downstream consumer, the firewall strictly strips `shadow_ratings[]`, all `measurement_status == "M3"` events, hidden `B4` posture rows, and internal `D4` sync-helper arrays, and appends the context-aware `"What We Did Not Assess"` manifest.
4. **Externalized Config (Decision D5):** Never hardcode behavioral thresholds or wording caveats in Python or frontend logic — keep them in `app/config/thresholds.yaml` *(planned)* tracked by `config_hash`.
5. **Interchangeable Model Slots (Decision D6):** Every ML/AI dependency sits behind a strict I/O slot contract (`Slot 0`, `Slot A+B`, `Slot C`, `Slot D`, `Slot E1`, `Slot E2`, `Slot F`, `Slot G`) — never locked to one vendor or library.
6. **Mandatory Wording (§3.7) & Privacy (§4.6):** Report observation → research context & caveat → leave decision to speaker; never use `"good"`/`"bad"`/`"poor"` or numeric targets on `E3`/`E4`; tag all LLM and HITL checklist output `"AI-written, unvalidated"` or `"AI-assisted, unvalidated"`; default auto-delete raw video/audio; support **Metrics-Only (Zero 3rd-Party Egress)** mode.
