# AI Presentation Coach

**An honest, research-grounded speaking practice coach that outputs an evidence-labeled practice profile — never a composite grade.**

`Status: Architecture & Spec Review (App Pending Sign-Off)` · `Product Contract: overall_score = null` · `Gating: Two-Axis (E1–E4 × M1–M3)` · `Privacy: Local-First + Default Media Auto-Delete` · `Models: Interchangeable Slots (D6)` · `Intake: Zero Manual Slide Timestamps`

[3-Tier Architecture](#3-tier-architecture-overview) · [Pluggable Model Slots](#pluggable-model-slot-architecture) · [Two-Axis Gating](#two-axis-gating--evidence-first-grading) · [Repository Layout](#repository-architecture) · [Interactive Explorer](#interactive-explorer--full-architecture-diagrams) · [Privacy Guardrails](#privacy--ethics-guardrails) · [P0 Blockers](#open-p0-blockers) · [Viewing Locally](#viewing-the-architecture--interactive-explorer)

---

## Core Product Identity

Most "AI speaking coaches" output opaque 0–100 grades, hallucinate filler counts using stock Whisper, or claim unproven improvements. **AI Presentation Coach** is engineered around peer-reviewed reliability ceilings and transparent measurement boundaries:

- **Evidence-Labeled Practice Profile — Never a Composite Grade:** Holistic human rater reliability on public speaking is only `0.63` (ETS RR-15-36 Table 5). This system **never** computes, stores, or displays an overall grade (`overall_score: null`).
- **Zero-Friction User Intake:** Drop a pre-recorded video (+ optional slide deck PDF + optional 1-line talk objective or pasted teacher rubric). Talk type (`Deck-Based` vs `No-Deck / Voice-Only`) is **auto-inferred** from PDF presence with a **1-click override** (`Props / Demo / Mixed` — speech-only, zero visual grading). **Zero manual slide-change timestamps are required.**
- **Research-First Two-Axis Gating (§3.2 & §3.6):** Every metric carries both **Research Evidence Tier (`E1`–`E4`)** and **Local Measurement Status (`M1`–`M3`)**. Every v1.0 detector starts at `M2` until local human-grounded validation (`V1`) passes and is logged against `pipeline_version`. Known unreliable detectors (such as stock Whisper for `S3` filler words) are hard-blocked at **`M3`**.
- **Interchangeable Model Slots (Decision D6):** Every ML/AI component sits behind a strict I/O contract (`Slot 0`, `Slot A+B`, `Slot C`, `Slot D`, `Slot E1`, `Slot E2`, `Slot F`, `Slot G`) — never locked to one vendor or library.
- **Privacy by Default (§4.6):** Raw uploaded/recorded video and audio are **auto-deleted after local feature extraction** (retaining only canonical §4.3 timestamped JSON events and isolated hidden shadow ratings), with a 1-click **Metrics-Only (Zero 3rd-Party Egress)** mode.

---

## 3-Tier Architecture Overview

Analysis is decoupled from delivery across three explicit priority tiers so the core system stays simple, fast, and verifiable while optional research-backed capabilities plug in cleanly:

- **Tier 1 — Core MVP (Simple, Local-First, Research-Backed):** Drop a video (+ optional PDF deck) → **3 Core Local Analyzers**:
  1. **Core Speech Analyzer (`S1–S4`)** — Unified Verbatim Timestamped ASR + Acoustic & Prosody DSP (`Slot A+B` + `Slot C`).
  2. **Core Body Analyzer (`B1`)** — High-FPS Pose & Hands wrist-motion energy (`Slot D`; Pose & Hands only in MVP).
  3. **Optional Static Slide Deck Analyzer (`D1a`, `D1c`; optional `D1b`)** — Track A on the PDF alone with **zero video sync** (`Slot E1`).
  Runs as a single Python FastAPI service + background worker + SQLite JSON + externalized YAML config (`config_hash`).
- **Tier 2 — Optional Research-Backed Plug-In Add-Ons:**
  1. **Dynamic Slide Usage — Track B (`D2`):** Automatic audio-to-PDF DTW alignment for slide-reading overlap (Mayer Redundancy `E3`, graded *separately* from static slide design — zero manual timestamps required) plus optional progressive reveal.
  2. **Goal-Conditioned HITL Binary Checklist + Claim–Delivery Co-Occurrence Timeline:** Grounded in **Prometheus 2**, **AutoRubric**, **PresentBench**, and **Wachsmuth et al. (2017)**. The speaker edits and approves atomic binary criteria *before* evaluation; output is timestamped *"Observed / Not clearly observed"* evidence + key claims overlaid on pitch/pause/gesture timelines — **zero numeric score**, avoiding zero-shot LLM verbosity, leniency, and position bias.
  3. **Solo-Practice Live Scaffolding (Optional / Future):** Minimal 1-cue + cooldown solo-rehearsal HUD consuming §4.3 events. Peer-reviewed HCI/VR studies (**Rhema** 2015, **Logue** 2015, **Presentation Trainer** 2016, **Chollet et al.** 2021, 2023–2025 VR/AR live-vs-delayed studies, and **Ochoa & Dominguez** 2020 RCT $d = 0.25$) show live cues help isolated solo habits only when ultra-sparse while breaking flow compared to post-upload feedback (`E2/Mixed` solo rehearsal; `E4/Contraindicated` in front of a live audience).
- **Tier 3 — Low-Priority / Non-Graded Backlog (Explicitly Demoted):** `D3` dwell time/slide (zero supporting studies; remove fixed bands), `D4` slide drift (sync helper only — never a speaker grade), `L1` Likert structure grade (optional ungraded prose + hidden `V3` shadow only), `L2` persuasion (`.23`) & word choice (`.41`) (NEVER grade), `B4` posture (ad hoc rules — hidden/deferred), **Automated Argument–Delivery Synergy Score** (**MARQ/DBATES**, Hasan et al., EMNLP 2021: 81.91% is competitive debate-only → Phase 2 research), and TED reference percentiles (**Chattoraj et al.**, 2020 speaker bias / TED ToU).

### End-to-End 3-Tier System Flow

```mermaid
flowchart LR
    subgraph intake["1. Zero-Friction Intake"]
        IN_MEDIA["Drop Video + Optional PDF + Optional 1-Line Objective / Rubric (Zero Manual Slide Timestamps)"]
        IN_ROUTE["Auto-Infer Deck-Based vs No-Deck (1-Click Override: Props / Demo / Mixed = Speech Only)"]
    end

    subgraph privacy["2. Privacy & Consent Gate (§4.6, TODO-02)"]
        GATE_PRIV["Consent Screen: Standard Mode vs Metrics-Only (Zero 3rd-Party Egress)"]
        PURGE["Default Retention: Auto-Delete Raw Video & Audio After Local Extraction"]
    end

    subgraph tier1["3. Tier 1 Core MVP (3 Local Analyzers)"]
        A_SP["Core Speech: Unified Verbatim ASR + Acoustic DSP (S1-S4)"]
        A_BD["Core Body: Pose & Hands Landmarker (B1)"]
        A_DA["Optional Static Deck Track A: PDF Alone, Zero Sync (D1a, D1c; Exp D1b)"]
    end

    subgraph tier2["4. Tier 2 Optional Plug-In Add-Ons"]
        P_DB["Track B Dynamic Slide Usage: Auto Audio-to-PDF DTW Sync (D2)"]
        P_HITL["HITL Binary Checklist + Claim-Delivery Timeline (Slot G LLM; Bypassed in Metrics-Only)"]
        P_LIVE["Future Solo-Practice Live Scaffolding (1-Cue Solo HUD Only; Never Live Audience)"]
    end

    subgraph store["5. Canonical Store & Externalized Config"]
        DB["§4.3 Event Store (SQLite JSON -> Postgres JSONB): Events + Hidden shadow_ratings[]"]
        YAML["app/config/thresholds.yaml (Decision D5: Thresholds, §3.7 Caveats, config_hash)"]
    end

    subgraph firewall["6. Two-Axis Gating & UI Projection Firewall"]
        GATING["Two-Axis Gate: E1-E4 x M1-M3 (v1.0 Starts at M2; Hard-Block M3)"]
        PROJ["UI Firewall: Strip shadow_ratings[], M3, Hidden B4 & Internal D4; Append 'What We Did Not Assess'"]
    end

    OUT["Evidence-Labeled Practice Profile (overall_score: null + Clickable Timeline + Claim-Delivery Overlay)"]

    IN_MEDIA --> IN_ROUTE
    IN_ROUTE --> GATE_PRIV
    GATE_PRIV --- PURGE

    GATE_PRIV --> A_SP
    GATE_PRIV --> A_BD
    GATE_PRIV --> A_DA

    A_SP --> DB
    A_BD --> DB
    A_DA --> DB

    A_SP -.-> P_DB
    A_DA -.-> P_DB
    P_DB -.-> DB

    DB --> GATING
    YAML --> GATING
    GATING -.->|"Standard Mode + User-Approved Binary Criteria"| P_HITL
    P_HITL -.-> DB

    GATING --> PROJ
    DB --> PROJ
    PROJ --> OUT
    PROJ -.->|"Future Solo-Rehearsal Stream"| P_LIVE
```

---

## Pluggable Model Slot Architecture

All ML/AI dependencies are isolated behind strict I/O slot contracts (Decision D6). Core local slots run with **zero external egress**, while optional hosted or self-hosted add-ons sit behind explicit consent boundaries.

```mermaid
flowchart LR
    subgraph inputs["Inputs"]
        I_VID["Video / Audio"]
        I_PDF["Optional PDF Deck"]
        I_GOAL["Optional Objective / Rubric"]
    end

    S0["Slot 0: Media Demuxer & Normalizer (Local Deterministic — e.g. ffmpeg)"]

    subgraph local_slots["Core Local Slots (Zero External Egress)"]
        SAB["Slot A+B (Unified or Split): Verbatim Timestamped ASR — S1, S2, S3 (HARD BLOCK Stock Whisper M3; P0 TODO-05)"]
        SC["Slot C: Acoustic & Prosody DSP — Speaker-Normalized F0 Semitones & RMS (S4, S5)"]
        SD["Slot D: Body Landmarker — High-FPS Pose & Hands Core (B1); +Face Deferred (B3/B4)"]
        SE1["Slot E1 (Track A — Static Deck, PDF Alone): Layout, Density, Contrast + Optional VLM A-E (D1a, D1b, D1c)"]
    end

    subgraph plugin_slots["Optional Plug-In & Selective-Egress Slots"]
        SB_ALT["Slot B Alt (Optional API): Commercial Filler-Flag ASR (Audio Egress + Consent)"]
        SE2["Slot E2 (Track B — Dynamic): Auto Audio-to-PDF DTW Aligner (D2 Overlap; D4 Helper Only)"]
        SF["Slot F (Optional Exp): On-Demand Gesture Classifier on 10s Flagged Clips (B2 Coarse Band)"]
        SG["Slot G (Pluggable Text LLM — §4.5 Contract): HITL Binary Checklist + Claims + Ungraded L1/L2 + Hidden Shadow"]
        HITL["HITL Gate: User Edits & Approves Atomic Binary Criteria Before Run"]
    end

    subgraph canon["Canonical §4.3 Signals"]
        SIG_SP["S1-S4 Core (+ S5 v1.0)"]
        SIG_BD["B1 Core (+ Optional B2-B3)"]
        SIG_DK["Track A (D1a-D1c) + Track B (D2)"]
        SIG_AI["HITL Binary Evidence + Claim Overlay + Ungraded Prose + Isolated Shadow"]
    end

    I_VID --> S0
    I_PDF --> SE1
    I_GOAL --> SG

    S0 --> SAB
    S0 -.-> SB_ALT
    S0 --> SC
    S0 --> SD
    S0 -.-> SE2

    SAB --> SIG_SP
    SB_ALT -.-> SIG_SP
    SC --> SIG_SP

    SD --> SIG_BD
    SD -.->|"10s Flagged Clips"| SF
    SAB -.->|"10s Excerpt"| SF
    SF -.-> SIG_BD

    SE1 --> SIG_DK
    SE1 -.-> SE2
    SAB -.-> SE2
    SE2 -.-> SIG_DK

    SG --> HITL
    HITL --> SG
    SAB -.-> SG
    SIG_SP -.-> SG
    SIG_BD -.-> SG
    SIG_DK -.-> SG
    SG -.-> SIG_AI
```

### Slot Contract Summary

| Slot | Role & I/O Contract | Boundary | Swappable Candidates (Not Locked) | Critical Guardrails & Hardening Caveats |
| :--- | :--- | :--- | :--- | :--- |
| **Slot 0** | Demux audio/video, normalize audio, extract high-FPS frames | Local deterministic | `ffmpeg`, GStreamer, PyAV | Preserves high-FPS frames for `Slot D` landmarks. |
| **Slot A+B** | **Unified Verbatim Timestamped ASR** (or Split A standard + B verbatim): word timestamps + `"um"`/`"uh"` fillers (`S1`, `S2`, `S3`) | Local fine-tune **or** External API (`Slot B Alt`) | **Local:** CrisperWhisper 2.0, WhisperD, fine-tuned verbatim Whisper • **API:** ElevenLabs Scribe, MAI-Transcribe, AssemblyAI | **`M3` HARD BLOCK:** Never use stock Whisper for `S3` (keeps only **2–10%** of fillers across 3 studies; prompting hits ~41% with hallucinations). **CrisperWhisper v1 is `CC-BY-NC`**; **v2.0 commercial license unverified** (`TODO-05`). Validate P & R on 150–400 fillers incl. Filipino English (`TODO-17`). Metrics-Only requires a local model. |
| **Slot C** | Acoustic & Prosody DSP: speaker-normalized $F_0$ semitones & RMS/clipping (`S4`, `S5`) | Local deterministic | Praat/`parselmouth` + `librosa`, openSMILE, pyworld | Reproducible, zero external egress. `S4` has `E2` support (Tanveer TED, 2,231 talks). |
| **Slot D** | High-FPS Body Landmarker: Pose & Hands wrist motion (`B1` Core); Face deferred (`B3`/`B4`) | Local CV | MediaPipe Pose/Hand, RTMPose/MMPose, DWPose | Pose & Hands only in Core MVP; stress-test podiums/occlusion (`TODO-12`). **Zero** face recognition, identity, demographic, or emotion inference. |
| **Slot E1** | **Track A (Static Slide Deck — PDF Alone, Zero Sync):** `D1a` density, `D1c` readability/contrast + optional `D1b` Assertion-Evidence | Local PDF/layout + optional VLM | `PyMuPDF` + WCAG/layout heuristics + optional swappable VLM | **Garner & Alley (2013)** Assertion-Evidence is `E1` for learning/1-week recall ($N \approx 110\text{–}111$), not persuasive pitches. **VLM-SlideEval (2025)** warns VLMs struggle on cross-slide narrative → keep `D1b` Experimental. |
| **Slot E2** | **Track B (Optional Dynamic Slide Usage — Video/Audio + PDF):** Auto audio-to-PDF DTW aligner (`D2` overlap) + optional progressive reveal | Local (Deck talks only) | DTW text/embedding aligner + optional pHash/`CLIP`/`SigLIP` | **Zero manual timestamps required** (`TODO-16`). Graded separately from Track A. `D4` drift is a **sync helper only**, never a speaker grade. |
| **Slot F** | **Optional Experimental Gesture Classifier:** 10s movement clip + excerpt → `illustrator` vs `other` (`B2`) | Local video model **or** Hosted Multimodal LLM | Multimodal LLM (Gemini 1.5 Pro precedent: `.80` acc / `.81` F1) or local video model (Hegde et al. 2026: `75.8%`) | Deferred from MVP (`TODO-13`). **Cascio Rizzo et al. (2025):** illustrators are only **6.5%** of movements → coarse band only after precision audit & pointing-rule decision. |
| **Slot G** | **Pluggable Text LLM (§4.5 Contract):** Transcript + gated metrics + approved HITL criteria → binary evidence, claims, ungraded `L1`/`L2` prose, hidden shadow 0–4 | Hosted text tier **or** Self-hosted open weights (bypassed in Metrics-Only) | OpenAI, Anthropic, Gemini, Prometheus 2 / self-hosted open weights | HITL binary checklists beat zero-shot Likert scores (verbosity/leniency/position bias). Never render numeric scores; pin model, prompt version, and parameters per run. |

---

## Two-Axis Gating & Evidence-First Grading

Every output is constrained by empirical human-agreement ceilings (**Wörtwein et al., 2015** model-vs-expert $r = .745$; **TIP** automated nonverbal $r = .61$ → realistic ceiling $r \approx 0.6$) and passes through a strict **Two-Axis Gate (`E1–E4` × `M1–M3`)** before rendering:

```mermaid
flowchart LR
    subgraph anchors["1. Empirical Research Anchors"]
        A_ETS["ETS RR-15-36 Table 5 ICCs: Vocal .75 (k=.21), Visual Aids .65, Nonverbal .64 | Org .50, Aud .51, Intro/Conc .47-.50 | Word Choice .41, Persuasion .23 (k=.12) | Holistic .63"]
        A_SL["Split Slide Evidence: Garner & Alley (2013) Assertion-Evidence (E1 learning) + Mayer CTML / Redundancy (E3) + PresentBench"]
        A_HITL["Goal & Argument Evidence: Prometheus 2 / AutoRubric / PresentBench (HITL Binary) + Wachsmuth (2017) | MARQ (2021) Debate-Only (Phase 2)"]
    end

    subgraph tiers["2. 3-Tier Priority Classification"]
        T1["Tier 1 Core MVP: S1 Pace, S2 Pauses, S3 Fillers (after TODO-05), S4 Pitch, B1 Gestures, D1a & D1c Static Deck"]
        T2["Tier 2 Optional Add-Ons: D1b Assertion-Evidence, D2 Dynamic Overlap, HITL Checklist + Claim Overlay, Solo Live HUD, S5, B2, B3, Reveal"]
        T3["Tier 3 Low-Prio / Non-Graded: D3 Dwell, D4 Drift Helper, L1 Likert (Notes + Hidden Shadow), L2 Persuasion, B4 Posture, MARQ Synergy, TED Percentiles"]
    end

    GATE{"Axis 2 Local Status Gate (All v1.0 Detectors Start at M2): M1 Validated | M2 Unvalidated | M3 Unreliable"}

    subgraph zones["3. Evidence-Labeled Practice Profile (overall_score: null)"]
        Z_MEAS["MEASURED (Shown): Deterministic Core Counts w/ Timestamps, Raw Values & E1-E4 / M1-M2 Badges"]
        Z_EXP["EXPERIMENTAL (Shown, Labeled): M2 Detectors, Track B D2, Static D1b & Coarse Bands (S3, B2, B3)"]
        Z_AI["HITL CHECKLIST & OBSERVATIONS ('AI-Assisted, Unvalidated'): Approved Binary 'Observed / Not Clearly Observed' + Claim-Delivery Timeline (Zero Score)"]
        Z_SHAD["HIDDEN SHADOW RATINGS (DB Only — Stripped by Firewall): L1 0-4 (Anchored on Org .50) + B4 Posture for Offline V3"]
        Z_EXCL["'WHAT WE DID NOT ASSESS' (Always Shown): No Overall Grade, Persuasion, Synergy Score, Topic, Props, LIWC, Demographics, D3/D4 Notice"]
        Z_BLK["M3 HARD BLOCKED (Never Rendered): e.g. Stock / Prompted Whisper Fillers (Keeps Only 2-10%)"]
    end

    A_ETS --> T1
    A_SL --> T1
    A_SL --> T2
    A_HITL --> T2
    A_ETS --> T3

    T1 --> GATE
    T2 --> GATE
    T3 -->|"L1 Shadow & B4 Only"| Z_SHAD
    T3 -->|"Never Graded / Explicitly Excluded"| Z_EXCL

    GATE -->|"M1 (or M2 Core Preview w/ M2 Badge per TODO-04)"| Z_MEAS
    GATE -->|"M2 Strict §3.6 Rule 3 / Optional Experimental"| Z_EXP
    GATE -->|"User-Approved HITL Criteria & Ungraded AI Prose"| Z_AI
    GATE -->|"M3 Unreliable"| Z_BLK
```

### Compact 3-Tier Metric Summary

| Priority Tier | Metrics & Features | Evidence Tier | UI Treatment & Hard Caveats |
| :--- | :--- | :--- | :--- |
| **Tier 1 — Core MVP** | `S1` Speaking pace, `S2` Pause profile, `S3` Filler rate *(blocked on `TODO-05`)*, `S4` Pitch variation ($F_0$), `B1` Gesture activity, `D1a` Slide text density, `D1c` Contrast & readability | `E2`–`E4` (`D1a` `E1`/`E3`) | **Measured** (descriptive raw values + timestamps + `E`/`M` badges; `S3` stays **Experimental** until `TODO-05` `V1` passes; zero numeric targets on `E3`/`E4`). |
| **Tier 2 — Optional Add-Ons** | `D1b` Assertion-Evidence (`E1` learning), `D2` Dynamic slide-reading overlap (`E3` Mayer), `G-CHK` HITL Binary Checklist + Claim–Delivery Timeline (`E2`/`E3`), `LIVE` Solo-Practice Scaffolding (`E2/Mixed` solo), `S5` Loudness, `B2` Illustrative gestures (`E1`, 6.5% base rate), `B3` Facing proxy, `REV` Cumulative reveal | `E1`–`E4` | **Experimental** or **AI-Assisted Checklist** (*"Observed / Not clearly observed"*, tagged `"AI-assisted, unvalidated"`, zero score). `LIVE` strictly solo rehearsal only — contraindicated with a live audience. |
| **Tier 3 — Low-Prio / Non-Graded** | `L1` Structure Likert, `L2` Persuasion & word choice, `D3` Dwell time/slide, `D4` Speech-to-slide drift, `B4` Posture/swaying, `SYN` Automated Synergy Score, TED percentiles | `Unvalidated` / `E4` / `Low` | **Never graded.** `L1` hidden `V3` shadow (+ optional ungraded prose); `L2` never scored (ETS ICC `.23`, $\kappa = .12$); `D3` descriptive timeline only (no fixed bands, `TODO-20`); `D4` sync helper only; `B4` hidden/deferred; `SYN` Phase 2 research only. |

> [!IMPORTANT]
> **Mandatory §3.7 Wording Pattern:** Report what happened (*"pitch varied by X semitones"*) → state research context & caveat → leave the choice to the speaker (*"Whether it matters for your audience is your call."*). Never display `"good"`, `"bad"`, or `"poor"` labels or `"aim for N WPM"` targets on `E3`/`E4` metrics, and never claim the tool improves speaking or reduces fillers.

---

## Repository Architecture

The workspace separates audited research documentation (`docs/`) from the future application & evaluation workspace (`app/`, currently holding only a placeholder `app/README.md` pending architecture sign-off). When signed off, this layout supports progression from a **Tier 1 single-service MVP** (FastAPI + background thread + SQLite JSON + YAML) to **Full v1.0 scale-out** (Next.js + FastAPI + Celery/cloud queue + Postgres JSONB + S3/GCS) without changing canonical §4.3 schemas or slot interfaces:

```text
ai-presentation-coach/
├── README.md                                  # Project overview, 3-tier diagrams & review guide (this file)
├── AGENTS.md                                  # Mandatory research, privacy & engineering rules
├── docs/
│   ├── index.html                             # Documentation & GitHub Pages entry hub
│   ├── status.md                              # Live workspace status & handoff log
│   ├── architecture/
│   │   ├── diagrams.md                        # Full audited 6-diagram spec, slot contracts & V1-V5 loop
│   │   └── interactive-explorer.html          # Zero-build 4-tab interactive architecture simulator
│   └── specs/
│       ├── README.md                          # Specifications & canonical contracts index
│       └── p0-blockers.md                     # Open P0 blockers (TODO-05/01/02/03/04) & P1-P2 backlog
└── app/
    ├── README.md                              # Placeholder — Status: Pending Architecture Sign-Off
    ├── config/                                # (planned — pending architecture sign-off) thresholds.yaml & presets
    ├── backend/                               # (planned — pending architecture sign-off) FastAPI, slots & firewall
    ├── frontend/                              # (planned — pending architecture sign-off) Report UI & claim overlay
    └── eval/                                  # (planned — pending architecture sign-off) Offline V1-V5 harness
```

**Quick Navigation Links:**
- Governance & Rules: [AGENTS.md](AGENTS.md) · [docs/status.md](docs/status.md) · [docs/specs/README.md](docs/specs/README.md) · [docs/specs/p0-blockers.md](docs/specs/p0-blockers.md)
- Architecture & Explorer: [docs/architecture/diagrams.md](docs/architecture/diagrams.md) · [docs/architecture/interactive-explorer.html](docs/architecture/interactive-explorer.html) · [docs/index.html](docs/index.html)
- Application Workspace: [app/README.md](app/README.md) *(placeholder — implementation pending architecture sign-off)*

---

## Interactive Explorer & Full Architecture Diagrams

- **[docs/architecture/diagrams.md](docs/architecture/diagrams.md)** — Complete audited specification containing all **6 deep-dive Mermaid diagrams** (zero-friction intake & privacy gate, 3-tier infrastructure & topology table, generalized pluggable model slots, research-backed 3-tier gating & full metric catalogue, `V1–V5` offline validation & promotion loop, and §4.3/§4.5 data-boundary flow).
- **[docs/architecture/interactive-explorer.html](docs/architecture/interactive-explorer.html)** (also reachable via **[docs/index.html](docs/index.html)**) — Standalone zero-build **4-tab interactive simulator** to test auto-inferred talk-type routing, privacy mode egress boundaries, two-axis `E1–E4 × M1–M3` gating, and the UI Projection Firewall. Open the HTML file directly in any browser locally, or publish `/docs` via GitHub Pages.

---

## Privacy & Ethics Guardrails

All processing adheres to §4.6 hard boundaries:

- **Default Raw-Media Auto-Delete:** Raw uploaded or recorded video and audio are deleted immediately after local feature extraction; only canonical §4.3 timestamped JSON events and isolated hidden `shadow_ratings[]` are retained.
- **Metrics-Only (Zero 3rd-Party Egress) Mode:** One-click privacy mode that bypasses all external LLMs and external ASR APIs, running strictly local analyzers only.
- **UI Projection & Privacy Firewall:** Strictly strips `shadow_ratings[]`, all `measurement_status == "M3"` events, hidden `B4` posture rows, and internal `D4` sync-helper arrays before any payload leaves the backend, and always attaches the context-aware `"What We Did Not Assess"` manifest.
- **Strictly Banned Capabilities:** Zero face recognition, zero identity tracking, zero demographic inference, zero emotion inference, zero opaque LIWC scores, zero cross-user leaderboards, and never commit raw recordings or `.env` files to Git.

---

## Open P0 Blockers

No detector may be promoted to `M1` or deployed to a live classroom before clearing these P0 gates (full details, citations, and P1–P2 backlog in [docs/specs/p0-blockers.md](docs/specs/p0-blockers.md)):

| Blocker | Scope | What Must Pass |
| :--- | :--- | :--- |
| **`TODO-05`** | Verbatim ASR (`Slot A+B`, `S3` Fillers) | Verify CrisperWhisper 2.0 commercial license (v1 is `CC-BY-NC`) vs commercial filler-flag API; validate **precision & recall** on 150–400 hand-labeled fillers (20–30 speakers incl. Filipino English, `TODO-17`). Stock Whisper remains permanently `M3` hard-blocked. |
| **`TODO-01`** | Rubric Skeleton (`PSCR`/`PSCR+` vs `NCA`+`TIP`) | Obtain written permission for PSCR / PSCR+ (© Lisa Schreiber) *or* confirm NCA Competent Speaker license terms + TIP nonverbal items 10–15 fallback, and complete a local Purposive Communication reliability check. |
| **`TODO-02`** | Consent & Retention Copy | Finalize pre-upload consent disclosures covering external LLM/ASR egress, Metrics-Only mode, default raw-media auto-delete, and §4.6 hard bans. |
| **`TODO-03` / `TODO-04`** | Instructor Governance Gates | Sign off on `V1` `M2 -> M1` precision threshold (proposed $\pm 10\%$ on 8/10 clips), mandatory dual `ICC(2,k)` + quadratic-weighted $\kappa$ reporting, and whether deterministic `M2` counts preview in Measured (`M2`-badged) or stay strictly under Experimental until `V1` passes. |

---

## Viewing the Architecture & Interactive Explorer

- **Browse directly on GitHub:** Open [docs/architecture/diagrams.md](docs/architecture/diagrams.md) to read the complete audited specification with all **6 GitHub-native Mermaid diagrams**, model slot contracts, full metric catalogue, and `V1–V5` validation loop, or review the P0 gates in [docs/specs/p0-blockers.md](docs/specs/p0-blockers.md).
- **Preview the Interactive 4-Tab Explorer locally:** Serve `docs/` with Python's built-in static HTTP server (zero build or dependencies):

```bash
python -m http.server 8000 --directory docs
```

Then open `http://localhost:8000/` ([docs/index.html](docs/index.html)) or `http://localhost:8000/architecture/interactive-explorer.html` ([docs/architecture/interactive-explorer.html](docs/architecture/interactive-explorer.html)) in your browser.

- **Implementation Status:** Code under [app/README.md](app/README.md) (`config/`, `backend/`, `frontend/`, `eval/`) has **not** been scaffolded yet and will begin only after architecture sign-off and review of the P0 blockers in [docs/specs/p0-blockers.md](docs/specs/p0-blockers.md).

Before contributing, review the mandatory guardrails in [AGENTS.md](AGENTS.md) and check active work in [docs/status.md](docs/status.md).
