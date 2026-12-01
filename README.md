# AI Presentation Coach

An honest, research-grounded speaking practice coach that turns a talk video into an **evidence-labeled practice profile — never a single overall grade** (`overall_score: null`). Built local-first with swappable model slots, transparent scientific caveats, and privacy by default.

> **Status:** Architecture & Spec Review. Phase 1 MVP code exists on the `dev-phase-1` branch (not yet on `main`) and is pre-release.

---

## How It Works (30-Second Overview)

1. **One PDF, uploaded once (zero manual timestamps):** Drop a pre-recorded video plus an optional slide PDF (and an optional goal, or a pasted or attached rubric as .txt, .md or .pdf; a rubric file is read on this computer and never kept, and its text goes into an editable box). That single slide PDF is the only deck upload and feeds both **Track A** (*your slides by themselves — clutter & contrast*) and optional **Track B** (*how you used those slides while talking — did you read them word-for-word?*, auto-synced to your voice). If slides appear in your video without a PDF upload, MVP skips slide grading cleanly and shows a gentle *"Have your slide PDF? Drop it for slide feedback"* hint.
2. **Auto Framing Gate (`Slot D`):** Before tracking gestures (`B1`), the app checks whether your upper body and wrists are visible. Full-body, podium, or greenscreen/cutout shots with visible hands run `B1` normally; cropped corner webcams (PiP), head-only crops, or screen-only voiceovers **auto-skip `B1`** and explain why in *"What We Did Not Assess"* instead of reporting fake `"0 gestures"`.
3. **Honest `M2` MVP scope (no professional graders required):** MVP runs real-speaker smoke tests ([test-videos.md](docs/specs/test-videos.md)) and a quick DIY count check on short self-clips, shipping honestly labeled **`M2`** (*not formally validated by human raters yet*). Formal multi-rater validation (`V1–V5`, `M2 -> M1` promotion) is deferred to **Future / Thesis & Capstone**.
4. **Privacy by default & zero vendor lock-in:** Raw video and audio auto-delete right after local feature extraction, a 1-click **Metrics-Only** mode disables all external API/LLM egress, and every ML/AI dependency sits behind an interchangeable slot contract (`Slot 0`–`Slot G`).

---

## End-to-End Flow

```mermaid
flowchart LR
    subgraph intake["1. Zero-Friction Intake"]
        IN["Drop Video + Opt 1 PDF + Opt Goal / Pasted or Attached Rubric"]
    end

    subgraph gate["2. Privacy & Routing Gate"]
        PRIV["Consent: Standard vs Metrics-Only + Auto-Delete Raw Media"]
        ROUTE["Auto-Infer Deck vs No-Deck (1-Click Props/Demo Override)"]
    end

    subgraph core["3. Core Local Analyzers (Tier 1)"]
        SP["Speech: Verbatim ASR + Prosody DSP (S1-S4)"]
        BD["Body: Pose & Hands + Auto Framing Gate (B1)"]
        DA["Static PDF Track A: Density & Contrast (D1a, D1c)"]
    end

    subgraph plugins["4. Optional Plug-Ins (Tier 2)"]
        DB["Dynamic Track B: Auto Voice-to-PDF Sync (D2)"]
        HITL["HITL Binary Checklist + Claim Overlay (Slot G LLM)"]
    end

    subgraph firewall["5. Gate, Firewall & Report"]
        FW["Two-Axis Gate (E1-E4 x M1-M3) + Firewall (Strip M3, Shadow, B4, D4)"]
        OUT["Honest Practice Profile (overall_score: null) + Exclusions"]
    end

    IN --> PRIV
    PRIV --> ROUTE
    ROUTE --> SP
    ROUTE --> BD
    ROUTE --> DA

    SP -.-> DB
    DA -.-> DB

    SP --> FW
    BD --> FW
    DA --> FW
    DB -.-> FW
    FW -.->|"Standard Mode + User-Approved Criteria"| HITL
    HITL -.-> FW
    FW --> OUT
```

---

## What's In Scope (At a Glance)

| Scope | What's Included | Honesty & Validation Rule |
| :--- | :--- | :--- |
| **Tier 1 — Core MVP** | Speech (`S1` pace, `S2` pauses, `S3` fillers via verbatim ASR, `S4` pitch), Body (`B1` gestures via Framing Gate), Static PDF Track A (`D1a` clutter, `D1c` contrast). Single Python service (`FastAPI` + SQLite JSON + YAML). | Ships honestly labeled **`M2`**: deterministic counts show under **Measured `[M2]`**; `S3` shows under **Experimental `[M2]`**. Tested via real-speaker smoke tests + quick DIY self-clip count check. |
| **Tier 2 — Optional Plug-Ins** | Dynamic Track B (`D2` slide-reading overlap via auto voice sync, opt `D1b` Assertion-Evidence, `M2` Experimental screen-share OCR disabled on whiteboards/code), HITL Binary Checklist + Claim–Delivery Overlay (`Slot G`), future solo-only 1-cue live HUD, `S5`/`B2`/`B3`/progressive reveal. | Labeled **Experimental `[M2]`** or **`"AI-assisted, unvalidated"`** (binary *"Observed / Not clearly observed"* only, zero numeric score). Live HUD strictly solo rehearsal only — never a live audience. |
| **Future / Thesis & Capstone** | Formal multi-rater validation (`V1–V5`: 30 talks × 3 raters, instructor session, `M2 -> M1` promotion), 20–30 speaker filler benchmark, **PSCR / PSCR+** rubric permission (MVP uses free **NCA + TIP**), debate-style synergy research (`SYN`), TED reference percentiles (`REF`). | Required before promoting any detector to **`M1`**, revealing hidden `L1` shadow ratings, or publishing institutional accuracy claims. |
| **Never Graded / Hard-Banned** | Overall composite grade (`overall_score: null`), stock/prompted Whisper fillers (`M3` hard block), `L2` persuasion/word choice, `D3` fixed sec/slide targets, `D4` slide drift as a grade, face recognition, demographics, emotion inference, opaque LIWC, leaderboards. | Enforced structurally by the **UI Projection & Privacy Firewall** and `AGENTS.md` guardrails. |

---

## Documentation Map

| Document | What You'll Find |
| :--- | :--- |
| [docs/architecture/system-flow.md](docs/architecture/system-flow.md) | **Diagrams 1–3:** Intake routing, Auto Framing Gate, 3-tier pipeline, and interchangeable `Slot 0`–`Slot G` contracts. |
| [docs/architecture/grading-and-data.md](docs/architecture/grading-and-data.md) | **Diagrams 4–6:** Two-axis gating, authoritative metric catalogue, MVP vs. Thesis testing, and §4.3/§4.5 privacy firewall. |
| [docs/research/references.md](docs/research/references.md) | Peer-reviewed citations, reliability ceilings, and full study details behind every design choice. |
| [docs/specs/blockers.md](docs/specs/blockers.md) | Active MVP engineering/privacy blockers and deferred Thesis/Capstone governance gates. |
| [docs/specs/test-videos.md](docs/specs/test-videos.md) | Real-speaker smoke-test video links covering stages, cutouts, PiP webcams, screen-only talks, and companion PDFs. |
| [docs/specs/v0.2-additions.md](docs/specs/v0.2-additions.md) | **v0.2 additions (owner, post-v0.1.1):** CPU/GPU allocation, custom rubric in Measurements and the timeline, run timing and hardware usage in the profile, timeline legend and plain labels. |
| [docs/collaboration/LOCKS.md](docs/collaboration/LOCKS.md) | GitHub Issues collab-lock protocol and `self-* → dev → main → Release` workflow. |
| [docs/architecture/interactive-explorer.html](docs/architecture/interactive-explorer.html) | Minimal-maintenance static HTML snapshot *(the Markdown docs above are the single source of truth)*. |
| [app/README.md](app/README.md) | Application workspace layout (`Status: Phase 1 MVP code on dev-phase-1, pre-release`). |
| [AGENTS.md](AGENTS.md) · [docs/status.md](docs/status.md) | Mandatory repository guardrails and current project status log. |

---

## Contributing (Humans & AI Agents)

1. **Follow the collab-lock protocol** in [docs/collaboration/LOCKS.md](docs/collaboration/LOCKS.md): claim an unassigned `lock` issue (assign yourself + comment `"claimed"` + re-check) **before** touching any files, and stay inside that issue's owned paths. Claim bite-sized child tasks only (never a `tracker`), and only once nothing under its "Depends on" is still open; ask the integrator issue for shared-file changes.
2. **Branch `self-<task>` from `dev` and open a PR into `dev`** with `Closes #<n>`. Never push directly to `dev` or `main`.
3. **Never force-push** (`--force`, `-f`, `--force-with-lease`) or delete `main`/`dev`, and never rewrite commits already pushed to a shared branch. GitHub blocks this for everyone, admins included.
4. Read [AGENTS.md](AGENTS.md) first — its research, privacy, and zero-footprint rules are mandatory.

---

## Repository Layout

```text
ai-presentation-coach/
├── README.md                                  # Project overview & doc map (this file)
├── AGENTS.md                                  # Mandatory research, privacy & repo rules
├── docs/
│   ├── status.md                              # Current project status & task queue
│   ├── architecture/
│   │   ├── system-flow.md                     # Diagrams 1–3: intake, pipeline & model slots
│   │   ├── grading-and-data.md                # Diagrams 4–6: gating, metrics, testing & firewall
│   │   ├── diagrams.md                        # Compatibility index for HTML snapshot links
│   │   └── interactive-explorer.html          # Static HTML snapshot (minimal maintenance)
│   ├── collaboration/
│   │   └── LOCKS.md                           # GitHub Issues collab-lock & PR/release workflow
│   ├── research/
│   │   └── references.md                      # Peer-reviewed citations & empirical caveats
│   └── specs/
│       ├── blockers.md                        # Open blockers & MVP vs. Thesis decisions
│       └── test-videos.md                     # Real-speaker smoke-test video batch (links only)
└── app/
    └── README.md                              # Layout of app/ (Phase 1 MVP code on dev-phase-1, pre-release)
```

---

## Core Privacy & Honesty Rules

- **Profile, never a single grade:** Holistic human rater reliability on public speaking is only `.63` ([ETS RR-15-36](docs/research/references.md)), so `overall_score` stays `null` everywhere.
- **Two honesty stickers & `M3` hard block:** Every metric carries Research Evidence (`E1`–`E4`) and Local Status (`M1`–`M3`). Known unreliable detectors — such as stock Whisper for `"um"`/`"uh"` fillers (keeps only 2–10%; [references.md](docs/research/references.md)) — are permanently blocked (`M3`).
- **Plain, non-judgmental copy (§3.7):** Never print `"good"`, `"bad"`, `"poor"`, or `"aim for N WPM"` targets on `E3`/`E4` metrics. Report what happened → share research context → leave the call to the speaker. Never claim the app improves speaking or reduces fillers.
- **Explicit AI labels:** All LLM observations and HITL checklist outputs are tagged `"AI-assisted, unvalidated"` or `"AI-written, unvalidated"`, show timestamped binary evidence (zero score), and never fabricate numbers.
- **Local-first privacy (§4.6):** Raw video and audio auto-delete after local feature extraction by default, **Metrics-Only Mode** prevents all 3rd-party egress, and face recognition, demographic/emotion inference, LIWC, and leaderboards are strictly banned ([AGENTS.md](AGENTS.md)).
