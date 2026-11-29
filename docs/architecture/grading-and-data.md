# Grading, Testing & Privacy Firewall (Diagrams 4–6)

> **Navigation:** [README](../../README.md) · [System Flow](./system-flow.md) · [Research References](../research/references.md) · [Blockers](../specs/blockers.md) · [Test Videos](../specs/test-videos.md)

This document explains **why there is never an overall grade, how every metric is gated and worded, what MVP tests vs. what a future Thesis/Capstone validates, and how the UI Privacy Firewall enforces hard data boundaries**.

---

## Plain-English Summary: Why There Is No Overall Grade

- **Human reliability ceiling:** Even trained human raters only agree at `.63` on a holistic public-speaking grade, and drop to `.41` on word choice and `.23` on persuasion ([ETS RR-15-36](../research/references.md)). Automated delivery models realistically peak around `r ≈ 0.6` ([Wörtwein et al., 2015](../research/references.md); [TIP](../research/references.md)). Because a single score hides more than it explains, `overall_score` is permanently `null`.
- **Two honesty stickers (Two-Axis Gating, §3.2 & §3.6):** Every metric carries both:
  - **Axis 1 — Research Evidence (`E1`–`E4`):** `E1` strong controlled/causal evidence · `E2` correlational/observational · `E3` design/learning principle with context caveats · `E4` contested or descriptive-only.
  - **Axis 2 — Local Measurement Status (`M1`–`M3`):** `M1` formally validated against human raters (recorded alongside `pipeline_version`) · `M2` working detector not yet formally human-validated (**where every MVP metric starts**) · `M3` known unreliable (**hard-blocked, never rendered** — e.g., stock or prompted Whisper for `S3` fillers).
- **Mandatory wording pattern (§3.7):** Report what happened (*"pitch varied by X semitones"*) → state research context and caveat → leave the choice to the speaker (*"Whether it matters for your audience is your call."*). Never display `"good"`, `"bad"`, `"poor"`, or numeric targets (`"aim for N WPM"`) on `E3`/`E4` metrics. Tag all AI notes and HITL checklist results `"AI-written, unvalidated"` or `"AI-assisted, unvalidated"`. Never claim the tool makes speakers better or reduces fillers.
- **MVP ships honestly at `M2` — no professional graders needed:** MVP does **not** require professors or formal rater panels. It runs real-speaker smoke tests ([test-videos.md](../specs/test-videos.md)) plus a quick DIY mechanical count check on 2–3 short unedited self-clips, displaying mature deterministic counts (`S1`, `S2`, `S4`, `B1`, `D1a`, `D1c`) under **Measured `[M2]`** and `S3` / optional `D1b` / `D2` under **Experimental `[M2]`**. Formal multi-rater validation (`V1–V5`, `M2 -> M1` promotion) is reserved for **Future / Thesis & Capstone**.

---

## Diagram 4 — Two-Axis Gating & 5 Output Buckets

```mermaid
flowchart LR
    subgraph anchors["1. Empirical Anchors & Rubric Reference"]
        R_ETS["Human Reliability Ceiling (ETS Table 5): Vocal .75, Visual .65, Nonverbal .64 | Persuasion .23, Holistic .63"]
        R_RUB["MVP Rubric Reference: Free NCA (8 items) + TIP (10-15) | Deferred (Thesis): PSCR / PSCR+"]
        R_SL["Split Slide Evidence: Static Assertion-Evidence (E1) + Mayer CTML / Redundancy (E3)"]
        R_HITL["Goal & Claims: HITL Binary Checklists + Claim-Evidence (Debate Synergy = Phase 2)"]
    end

    subgraph tiers["2. Priority Tiers & Two-Axis Gate"]
        T1["Tier 1 Core MVP: S1, S2, S3 (Verbatim), S4, B1 (Framed), D1a, D1c"]
        T2["Tier 2 Optional Plug-Ins: D1b, D2, G-CHK, LIVE, S5, B2, B3, REV"]
        T3["Tier 3 Never Graded: D3, D4, L1 Likert, L2, B4, SYN, REF"]
        GATE{"Axis 2 Gate (MVP Starts at M2): M1 Validated | M2 Unvalidated | M3 Blocked"}
    end

    subgraph profile["3. 5 Output Buckets (overall_score: null) + M3 Drop"]
        Z1["1. Measured [M2 / M1]: Deterministic Core Counts, Timestamps & E/M Badges"]
        Z2["2. Experimental [M2]: S3 Fillers, Static D1b, Track B D2 & Coarse Bands (B2, B3)"]
        Z3["3. AI-Assisted Checklist & Notes: Approved Binary Evidence + Claim Overlay (Zero Score)"]
        Z4["4. Hidden Shadow Drawer (DB Only): L1 0-4 + B4 Posture (Stripped from UI)"]
        Z5["5. 'What We Did Not Assess' (Always Shown): No Overall Grade, Skipped B1/Slides, D3/D4, L2"]
        DROP["M3 Hard Block (Dropped): Stock / Prompted Whisper Fillers (Keeps Only 2-10%)"]
    end

    R_ETS --> R_RUB
    R_SL --> R_RUB
    R_RUB --> T1
    R_RUB --> T2
    R_HITL --> T2
    R_ETS --> T3

    T1 --> GATE
    T2 --> GATE
    T3 -->|"Shadow & B4 Only"| Z4
    T3 -->|"Explicitly Excluded"| Z5

    GATE -->|"M1 (or MVP Core M2)"| Z1
    GATE -->|"M2 Experimental"| Z2
    GATE -->|"Approved HITL & Prose"| Z3
    GATE -->|"M3 Unreliable"| DROP
```

---

## Authoritative Metric Catalogue

### Core MVP Metrics (Tier 1 — Ships Honestly Labeled `M2`)

| ID | Metric | Evidence | MVP Bucket | Caveats & Research Backing |
| :--- | :--- | :--- | :--- | :--- |
| **S1** | Speaking pace & variation | `E4` | Measured `[M2]` | Flags config extremes only; cite 120–180 WPM strictly as a contested textbook norm, never a target ([Miller et al., 1976](../research/references.md)). |
| **S2** | Pause profile | `E4` | Measured `[M2]` | Descriptive inter-word gap counts and lengths only; zero value judgment. |
| **S3** | Filler-word rate | `E4` (impact) | Experimental `[M2]` | Requires verbatim ASR (`Slot A+B`); stock/prompted Whisper hard-blocked as **`M3`** (keeps 2–10%). Never claim tool reduces fillers ([references.md](../research/references.md)). |
| **S4** | Pitch variation (F₀) | `E2` | Measured `[M2]` | Speaker-normalized semitones; backed by TED prosody analysis ([Tanveer et al., 2019](../research/references.md)). |
| **B1** | Gesture activity timeline | `E2` (energy) / `E4` (target) | Measured `[M2]` | Pose & Hands wrist motion; descriptive, no target. `Slot D` Auto Framing Gate skips cropped PiP/screen-only clips cleanly ([Cascio Rizzo et al., 2025](../research/references.md)). |
| **D1a** | **Track A (Static):** Slide text density / clutter | `E1` (A-E clutter) / `E3` (Mayer) | Measured `[M2]` | Deterministic word count and text-wall clutter on PDF alone — zero video sync required. |
| **D1c** | **Track A (Static):** Contrast & readability | `E3` (CTML / WCAG) | Measured `[M2]` | Deterministic font-size and contrast readability heuristics on PDF alone ([SLATE](../research/references.md)). |

### Optional Plug-In Metrics (Tier 2 — Experimental / AI-Assisted)

| ID | Metric / Feature | Evidence | Bucket | Caveats & Research Backing |
| :--- | :--- | :--- | :--- | :--- |
| **D1b** | **Track A (Static):** Assertion-Evidence layout | `E1` (learning) | Experimental `[M2]` | Takeaway headline + visual evidence beats bullet walls on learning and 1-week recall, not sales persuasion ([Garner & Alley, 2013](../research/references.md)); VLMs struggle on cross-slide coherence ([VLM-SlideEval, 2025](../research/references.md)). |
| **D2** | **Track B (Dynamic):** Slide-reading overlap | `E3` (Mayer Redundancy) | Experimental `[M2]` | Graded separately from Track A via auto audio-to-PDF DTW sync (zero manual timestamps; [Mayer CTML](../research/references.md)). |
| **G-CHK** | HITL Binary Checklist + Claim–Delivery Overlay | `E2` (HITL) / `E3` (claims) | AI-Assisted Checklist | User approves atomic binary criteria before run → timestamped *"Observed / Not clearly observed"* + claim overlay on delivery timeline, zero score ([Prometheus 2 / AutoRubric / PresentBench](../research/references.md); [Wachsmuth et al., 2017](../research/references.md)). |
| **S5** | Loudness & audibility | `E4` | Measured `[M2]` | Optional clipping and low-volume extreme flags only. |
| **B2** | Illustrative-gesture share | `E1` (construct) | Experimental `[M2]` | Deferred `Slot F` coarse band only; illustrators are only 6.5% of movements ([Cascio Rizzo et al., 2025](../research/references.md); [Hegde et al., 2026](../research/references.md)). |
| **B3** | Facing-the-audience proxy | `E2` / `E4` | Experimental `[M2]` | Head orientation only (explicitly **not** eye-gaze tracking); requires deferred Face landmarker. |
| **REV** | **Track B (Dynamic):** Cumulative visual reveal | `E2` | Experimental `[M2]` | Future frame-diff check for progressive element reveals synced to narration ([Ito & Ichikawa](../research/references.md)). |
| **LIVE** | Solo-Practice Live Scaffolding | `E2/Mixed` (solo); `E4/Contraindicated` (live audience) | Future Deferred Add-On | Minimal 1-cue + cooldown solo-rehearsal HUD only; live cues break flow vs. delayed feedback ([Tanveer et al., 2015](../research/references.md); [Chollet et al., 2021](../research/references.md)). |

### Never Graded / Explicitly Excluded (Tier 3 & Backlog)

| ID | Metric / Feature | Evidence | Treatment | Why Not Graded |
| :--- | :--- | :--- | :--- | :--- |
| **L1** | Structure & clarity Likert score | `Unvalidated` (ETS `.47–.50`) | Optional ungraded prose + hidden shadow 0–4 | Zero-shot LLM Likert scores show verbosity and leniency bias; hidden shadow anchored on Organization (`.50`) for offline Thesis `V3` only ([ETS RR-15-36](../research/references.md)). |
| **L2** | Persuasion & word choice | `Low` (ETS `.23` / `.41`, κ = .12) | **Never graded** (ungraded note or omit) | Research actively argues against scoring ([ETS RR-15-36](../research/references.md)). |
| **D3** | Time per slide (dwell) | `E4` (zero studies) | Descriptive timeline relative to speaker median | No study links uniform sec/slide to quality; all fixed bands (`10/20/30`, `12–60s`) removed ([blockers.md](../specs/blockers.md)). |
| **D4** | Speech-to-slide drift | `None found` | Internal DTW sync helper only (stripped by firewall) | Good speakers skip slides or take Q&A — never a speaker grade. |
| **B4** | Posture & swaying | `E4` (ad hoc rules) | Hidden / deferred (stripped by firewall) | Prior automated posture rules were ad hoc. |
| **SYN** | Automated Argument–Delivery Synergy Score | `E2` (debate only) | **Not graded** (Phase 2 research) | Debate accuracy does not generalize to custom talks; replaced by visual Claim–Delivery overlay ([Hasan et al., 2021](../research/references.md)). |
| **REF** | TED reference percentiles | `Deferred` | Deferred (show raw semitones first) | Requires TED speaker/demographic bias audit and Terms of Use check ([Chattoraj et al., 2020](../research/references.md); [Tanveer et al., 2019](../research/references.md)). |

---

## Diagram 5 — MVP Real-Speaker Testing vs. Future Thesis Validation (`V1–V5`)

MVP ships cleanly with **zero professional graders required**, while preserving a rigorous `V1–V5` promotion path for a future Thesis or Capstone (reporting both `ICC(2,k)` and quadratic-weighted κ, with expert vs. non-expert agreement separated).

```mermaid
flowchart TD
    subgraph mvp_now["Track 1 — NOW: MVP Real-Speaker Testing (No Professors Required)"]
        M_SMOKE["Real-Speaker Smoke Tests (test-videos.md: Stages, Cutouts, PiP, Screen-Only, PDFs)"]
        M_DIY["Quick DIY Mechanical Count Check (2-3 Short Unedited Self-Clips for Verbatim S3)"]
        M_CONT["Automated Contract Tests (M3 Hard-Block, Firewall Strip, overall_score: null)"]
        M_SHIP["MVP Release (Honestly Labeled M2: Measured [M2] Core + Experimental [M2] S3 / D1b / D2)"]
    end

    subgraph thesis_later["Track 2 — LATER: Future Thesis / Capstone Validation (V1-V5)"]
        T_DATA["Human Corpora & Instructor Session (30 Talks x 3 Raters, SOPHIAS / TED / Chollet, 20-30 Speaker Filler Set)"]
        T_RUB["Rubric Alignment: Free NCA + TIP Baseline (or Licensed PSCR / PSCR+ for Formal Thesis)"]
        V1["V1: Detector Accuracy vs Hand Labels (+/-10% on 8/10 Clips + S3 Precision & Recall)"]
        V2["V2: Rubric Ceiling (Dual ICC(2,k) + Weighted Kappa; Target r ~ 0.6)"]
        V3["V3: Hidden L1 Shadow & HITL Checklist Bias Audit (Verbosity / Leniency)"]
        V45["V4: Report Comprehension (5-8 Speakers) & V5: Accent / Group Fairness (Filipino English)"]
        G_PROM{"Meets Formal Validation Gates?"}
        PROM["Promote M2 -> M1 (Logged w/ pipeline_version) or Optional Shadow Reveal"]
        TUNE["Keep M2 / Block M3 & Tune thresholds.yaml Offline (No Re-Recording)"]
    end

    M_SMOKE --> M_CONT
    M_DIY --> M_CONT
    M_CONT --> M_SHIP

    M_SHIP -.->|"Optional Future Expansion"| T_DATA
    T_RUB --> T_DATA
    T_DATA --> V1
    T_DATA --> V2
    T_DATA --> V3
    T_DATA --> V45

    V1 --> G_PROM
    V2 --> G_PROM
    V3 --> G_PROM
    V45 --> G_PROM

    G_PROM -->|"Pass"| PROM
    G_PROM -->|"Fail / Refine"| TUNE
    TUNE -.->|"Re-score persisted §4.3 features"| V1
```

---

## Diagram 6 — Data Retention, §4.3 Event Store & UI Privacy Firewall

Raw video and audio are purged immediately after local feature extraction by default (`§4.6`), leaving only lightweight timestamped §4.3 JSON events, externalized YAML `config_hash` provenance, and isolated hidden shadow rows that the UI Firewall strips before anything reaches a screen.

```mermaid
flowchart LR
    subgraph ephem["1. Ephemeral Media Zone"]
        RAW["Uploaded / Recorded Video & Audio"]
        PURGE["Default Auto-Delete Purge (Immediately After Local Extraction)"]
    end

    subgraph store["2. Canonical §4.3 Event Store (Persisted)"]
        HDR["Run Provenance: session_id, pipeline_version, config_hash, talk_type, privacy_mode"]
        EVTS["events[] Array: metric, timestamps, value, E1-E4, M1-M3, caveat_key + Track A"]
        VAL["Validation Registry (§3.6 Rule 4): Detector Status Bound to pipeline_version"]
        CHK["Opt HITL Record: approved_criteria[], binary evidence, claim_timestamps[]"]
        SHAD["Isolated shadow_ratings[] (L1 0-4 + Hidden B4 Posture; Never Rendered)"]
    end

    subgraph llm["3. Strict §4.5 LLM & HITL Boundary (Skipped in Metrics-Only)"]
        H_APP["HITL Gate: User Edits & Approves Atomic Binary Criteria"]
        L_IN["Allowed Input Filter: Clean Transcript + Gated Metrics + Approved Criteria"]
        L_RUN["Pinned Slot G LLM Run (Model, Prompt Version & Params Logged)"]
        L_VAL["Schema & Policy Validator (Blocks Missing Timestamps, Invented Numbers, Grades, Good/Bad on E3-E4)"]
    end

    subgraph firewall["4. UI Projection & Privacy Firewall"]
        STRIP["Strip M3, shadow_ratings[], Hidden B4 & Internal D4; Attach §3.7 Caveats & AI Tags"]
        CO["Join Claim Timestamps w/ Pitch, Pause & Gesture Events (Visual Overlay Only)"]
        EXCL["Append Context-Aware 'What We Did Not Assess' Manifest + overall_score: null"]
    end

    subgraph out["5. Consumers"]
        UI["Post-Upload Report UI (Clickable Timeline + Evidence Profile)"]
        LIVE["Future Solo-Practice 1-Cue HUD (Solo Only)"]
        OFF["Offline Re-Scoring & Thesis V1-V5 Audits (No Re-Recording)"]
    end

    RAW -->|"Local analyzers extract features"| EVTS
    RAW --> PURGE

    HDR --- EVTS
    HDR --- VAL
    HDR --- CHK
    HDR --- SHAD

    H_APP --> L_IN
    EVTS -->|"Gated summary only"| L_IN
    L_IN --> L_RUN
    L_RUN --> L_VAL
    L_VAL -->|"Binary evidence + claims"| CHK
    L_VAL -->|"Ungraded L1/L2 prose"| EVTS
    L_VAL -->|"Hidden 0-4 shadow"| SHAD

    EVTS --> STRIP
    VAL --> STRIP
    CHK --> STRIP
    STRIP --> CO
    CO --> EXCL
    EXCL --> UI
    EXCL -.-> LIVE

    EVTS -->|"Raw features"| OFF
    CHK -->|"Binary audit"| OFF
    SHAD -->|"Offline V3 only"| OFF
```
