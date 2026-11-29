# AI Presentation Coach — Infrastructure, Data Flow & Research-Backed Grading Diagrams

> **Navigation:** [Project README](../../README.md) · [Interactive 4-Tab Explorer](./interactive-explorer.html) · [Docs Hub](../index.html) · [Specs Index](../specs/README.md) · [P0 Blockers](../specs/p0-blockers.md) · [Repo Status](../status.md)

> Synthesized and audited against the **v1.0 Prototype Spec**, the **v1.1 Hardening Pass** (Nov 17–18, 2026), and a targeted **Peer-Reviewed Literature Verification Pass**. All AI/ML components are generalized as **interchangeable functional slots** defined by strict I/O contracts rather than locked to specific vendors or libraries.

> [!NOTE]
> **3-Tier Architecture At a Glance (Honest, Evidence-Labeled Feedback Profile — Never an Overall Grade):**
> - **Tier 1 — Core MVP (Simple, Zero-Friction, Research-Backed):** Drop a video (+ optional PDF deck) → **3 Core Local Analyzers** (Unified Verbatim Timestamped ASR + Acoustic DSP `S1–S4`, Body Pose & Hands `B1`, Optional Static Slide Deck Analyzer `D1a–D1c`) + single Python service (FastAPI + SQLite JSON + YAML) + default raw-video auto-delete.
> - **Tier 2 — Optional Research-Backed Add-Ons (Plug-In Modules):** (1) **Dynamic Slide Usage (`D2`)** via automatic audio-to-PDF sync (zero manual timestamps required), (2) **Goal-Conditioned HITL Binary Checklist + Claim–Delivery Co-Occurrence Timeline** (user edits/approves criteria; timestamped *"Observed / Not clearly observed"* only, zero score), and (3) **Solo-Practice Live Scaffolding** (optional/future 1-cue solo rehearsal consumer of §4.3 events — never live audience).
> - **Tier 3 — Low-Priority / Non-Graded Backlog (Explicitly Demoted):** `D3` (time/slide), `D4` (slide drift — sync helper only), `L1` (Likert structure grade — optional ungraded prose + hidden V3 shadow only), `L2` (persuasion/word choice — NEVER grade), `B4` (posture), **Automated Argument–Delivery Synergy Score** (Phase 2 research), and TED reference percentiles (`TODO-06`/`TODO-14`).

---

## 1. Zero-Friction Input Modes, Auto-Inferred Routing & Privacy Gate

User intake is designed for **minimal friction**: drop a video, optionally drop a PDF deck (which auto-infers `Deck-Based` vs `No-Deck` with a 1-click override — **no required manual slide-change timestamps**), and optionally add a 1-line talk objective or pasted teacher rubric.

> [!IMPORTANT]
> **Why Post-Upload Is Core — and Where Live Coaching Actually Fits:** It is **not** that zero research exists on during-recording coaching; rather, peer-reviewed HCI and VR/AR studies reveal a clear **awareness vs cognitive-load trade-off**. **Rhema** (Tanveer et al., 2015) and **Logue** (Damian et al., 2015) showed live cues help isolated habits *only* when ultra-sparse and threshold-based (dashboards split attention). **Presentation Trainer** (Schneider et al., 2016; $N = 40$) used quasi-experimental tool-logged outcomes with ~20% filler detection and no filler reduction. **Chollet et al. (2021)** (63 recruited / 6 dropped; 4 crowd raters) found live feedback boosted motivation while **after-action feedback beat live for personalized training outcomes**, and **2023–2025 VR/AR live-vs-delayed studies** (e.g., *Ovation* / Univ. of Twente) confirmed live cues break psychological flow while delayed feedback produces more stable improvement. **Ochoa & Dominguez (2020)** found a negligible RCT gain ($d = 0.25$, `<4%` of max grade, filled pauses barely changed). Therefore, **Post-Upload** is Core (`E2`), and **During-Recording Live Coaching** is positioned honestly as an **Optional / Future "Solo-Practice Scaffolding" Mode** (`E2/Mixed` solo rehearsal, 1 minimal cue + cooldown gap; `E4/Contraindicated` in front of a live audience).

```mermaid
flowchart TD
    subgraph capture["1. Media Capture Modes (Zero-Friction Default)"]
        IN_UP["Core Default: Drop Pre-Recorded Video File (Core MVP, Prototype & Full v1.0)"]
        IN_REC["Full v1.0 Option: In-App MediaRecorder — Browser or Mobile (Captures clip, submits post-upload)"]
        IN_LIVE["Optional / Future Add-On: Solo-Practice Live Scaffolding (1 minimal cue + cooldown; solo rehearsal ONLY, never live audience)"]
    end

    subgraph optional_in["2. Optional Zero-Friction Companion Inputs"]
        IN_PDF["Optional Slide Deck PDF (Auto-infers Deck-Based vs No-Deck w/ 1-click override; P2 non-PDF & length limits in TODO-18)"]
        IN_GOAL["Optional 1-Line Talk Objective or Pasted Teacher Rubric (Triggers HITL Binary Checklist + Claim-Delivery Timeline)"]
        TIM_AUTO["Slide Timing Default: ZERO Manual Timestamps Required (Track A needs no sync; Track B uses auto audio-to-PDF DTW — TODO-16)"]
        TIM_OPT["Power-User Timing Override (Optional): Quick timestamp tweak or future clicker/presenter event log (SOPHIAS)"]
    end

    subgraph meta["3. Auto-Inferred Context + 1-Click Overrides"]
        CTX_TYPE["Talk Type: Auto-Inferred Deck-Based vs No-Deck / Voice-Only (1-click override to Props-Demo / Mixed)"]
        CTX_SET["Optional Setting: Class / Pitch / Lab-Research / Other (selects YAML caveat presets)"]
        CTX_LANG["Language: English Validated Only (Filipino English accuracy unverified — TODO-05 & TODO-17)"]
    end

    subgraph privacy["4. Consent, Privacy & Retention Gate (P0 TODO-02, §4.6)"]
        CONSENT["Explicit Consent Screen — Discloses External LLM Text/Frame Egress & Optional External Verbatim ASR Audio Egress"]
        RET["Default Retention Policy — Auto-Delete Raw Video/Audio After Processing; Retain §4.3 Events & Shadow Ratings"]
        BAN["Hard Prohibitions — No Face Recognition, No Demographic or Emotion Inference, No LIWC Opaque Scores, No Leaderboards"]
        MODE_STD["Standard Mode — Core Local Analyzers + Optional Plug-In AI (LLM / HITL Checklist / External Verbatim ASR)"]
        MODE_LOC["Metrics-Only Privacy Mode — Zero 3rd-Party Egress (Strictly Local Analyzers Only; Local Verbatim ASR Only)"]
    end

    subgraph local_disp["5. Local Analyzer Dispatch (By Auto-Inferred / Overridden Talk Type)"]
        W_DECK["Deck-Based (PDF Uploaded): Speech + Body (if video) + Static Deck Track A (+ Optional Dynamic Track B)"]
        W_VOICE["No-Deck / Voice-Only: Speech + Body (if video present; audio-only skips Body); Skip Deck Tracks"]
        W_PROPS["Props / Demo / Mixed (1-Click Override): Speech Analyzer Only — Zero Visual Grading"]
    end

    subgraph ai_disp["6. Optional AI Add-On Dispatch (Gated by Privacy Mode)"]
        AI_ON["Pluggable Text LLM Enabled — Optional HITL Objective Checklist + Claim-Delivery Overlay + L1/L2 Ungraded Notes (+ Hidden Shadow)"]
        AI_OFF["External AI Bypassed — Renders Local Measured + Static Deck + Experimental + Exclusions Only"]
    end

    IN_UP -->|"Finished file"| CONSENT
    IN_REC -->|"Captures clip, submits post-upload"| CONSENT
    IN_LIVE -.->|"Consumes §4.3 timestamped events (solo rehearsal only)"| LIVE_UI["Minimal Single-Cue Solo Practice HUD (E2/Mixed solo; Contraindicated live audience)"]

    IN_PDF --> CTX_TYPE
    IN_PDF --> CONSENT
    IN_GOAL --> CONSENT
    TIM_AUTO --> CONSENT
    TIM_OPT -.-> CONSENT

    CTX_TYPE --> CONSENT
    CTX_SET --> CONSENT
    CTX_LANG --> CONSENT

    CONSENT --- RET
    CONSENT --- BAN
    CONSENT --> MODE_STD
    CONSENT --> MODE_LOC

    MODE_STD --> W_DECK
    MODE_STD --> W_VOICE
    MODE_STD --> W_PROPS
    MODE_STD --> AI_ON

    MODE_LOC --> W_DECK
    MODE_LOC --> W_VOICE
    MODE_LOC --> W_PROPS
    MODE_LOC --> AI_OFF
```

---

## 2. 3-Tier Simplified Infrastructure & Data Flow

This diagram separates **analysis from delivery** (Principle 6), highlights the **3-Core-Analyzer MVP** (single Python service, minimal moving parts), cleanly plugs in **Optional Research-Backed Add-Ons**, and enforces an explicit **UI Projection & Privacy Firewall** so hidden `shadow_ratings[]` and blocked `M3` items never reach the UI.

```mermaid
flowchart LR
    subgraph client["Client & Zero-Friction Intake"]
        UI_IN["Drop Video + Optional PDF + Optional Objective / Rubric + Consent Gate"]
        UI_OUT["Report UI — Video Player + Clickable Timeline + Claim-Delivery Overlay + Evidence-Labeled Profile"]
    end

    subgraph orch["Orchestration Layer (Swappable Topology)"]
        INTAKE["Intake API & Consent / Auto-Inference Router"]
        MVP_APP["Core MVP & Part 5 Prototype: Single Python Service (FastAPI) + Background Thread"]
        FULL_Q["Full v1.0 Scale-Out: Web Frontend + FastAPI + Async Task Queue (Celery / Cloud Queue)"]
    end

    subgraph prep["Ephemeral Media & Preprocessing"]
        MEDIA_ST["Ephemeral Media Store — Local Folder (MVP/Proto) / S3-GCS (v1.0) — Auto-Deleted After Processing"]
        DEMUX["Slot 0 Demuxer (e.g. ffmpeg) — Split & Normalize Audio, Extract Frames"]
    end

    subgraph tier1["Tier 1 — Core MVP Local Analyzers (3 Simple Local Services)"]
        C_SPEECH["1. Core Speech Analyzer — Unified Verbatim Timestamped ASR (or Split A+B) + Acoustic DSP (S1-S4 Core; S5 v1.0)"]
        C_BODY["2. Core Body Analyzer — Pose & Hands Landmarker (B1 Core; +Face B3/B4 & B2 Triggers Deferred)"]
        C_DECK_A["3. Optional Static Slide Deck Analyzer (Track A — PDF Alone, ZERO Video Sync): D1a Density, D1b Assertion-Evidence, D1c Readability"]
    end

    subgraph tier2["Tier 2 — Optional Research-Backed Plug-In Add-Ons"]
        ADD_DECK_B["Add-On A — Dynamic Slide Usage (Track B): Auto Audio-to-PDF Alignment for D2 Redundancy (+ Optional Progressive Reveal)"]
        ADD_HITL["Add-On B — Goal-Conditioned HITL Checklist + Claim-Delivery Overlay (Slot G LLM; User Approves Binary Criteria; Zero Score)"]
        ADD_LIVE["Add-On C (Future) — Solo-Practice Live Scaffolding (Minimal 1-Cue Consumer of §4.3 Events)"]
        ADD_B2["Optional Experimental — On-Demand B2 Gesture Classifier (Slot F — 10s Flagged Clips Only; Deferred from MVP)"]
    end

    subgraph ext_opt["External Egress Boundary (Consent Req.; Skipped in Metrics-Only Mode)"]
        EXT_S3["Optional External Verbatim ASR API (Slot B Alt — Only if Local Verbatim Model Not Used)"]
        EXT_LLM["Pluggable Text LLM Provider (Slot G — Transcript + Metrics + Approved Checklist; Strict §4.5 Contract)"]
    end

    subgraph persist["Canonical Persistence & Config"]
        EVT_DB["Canonical Event Store (§4.3 JSON) — SQLite JSON (MVP/Proto) / Postgres JSONB (v1.0) — Events, Raw Features & Hidden Shadow Ratings"]
        CFG["Externalized Config (YAML / DB) — Threshold Hypotheses (D5), §3.7 Caveats, Presets (config_hash)"]
    end

    subgraph firewall["Gating & UI Privacy Firewall"]
        GATE["Two-Axis Gating Engine — Attach E1-E4, M1-M3 & Priority Tier; Enforce §3.6 4 Rules"]
        UI_PROJ["UI Projection Firewall — Strips Shadow Ratings, M3 Metrics & Hidden B4; Appends 'What We Did Not Assess'"]
    end

    UI_IN --> INTAKE
    INTAKE --> MVP_APP
    INTAKE --> FULL_Q
    MVP_APP --> MEDIA_ST
    FULL_Q --> MEDIA_ST
    MEDIA_ST --> DEMUX

    DEMUX -->|"Normalized Audio"| C_SPEECH
    DEMUX -.->|"Audio (Only if External S3 API Chosen)"| EXT_S3
    DEMUX -->|"High-FPS Frames"| C_BODY
    INTAKE -->|"Optional PDF Alone"| C_DECK_A

    C_SPEECH -->|"Transcript + S1-S4 Events"| EVT_DB
    EXT_S3 -.->|"Verbatim S3 Events"| EVT_DB
    C_BODY -->|"B1 Events"| EVT_DB
    C_DECK_A -->|"Static Track A (D1a-D1c)"| EVT_DB

    C_SPEECH -->|"Transcript"| ADD_DECK_B
    C_DECK_A -->|"Slide Text"| ADD_DECK_B
    ADD_DECK_B -->|"Dynamic Track B (D2)"| EVT_DB

    C_BODY -.->|"10s Flagged Movement Clips"| ADD_B2
    C_SPEECH -.->|"10s Excerpt"| ADD_B2
    ADD_B2 -.->|"Coarse B2 Band"| EVT_DB

    EVT_DB --> GATE
    CFG --> GATE

    GATE -->|"Transcript + Gated Metrics + Approved Criteria"| ADD_HITL
    ADD_HITL --> EXT_LLM
    EXT_LLM -->|"Timestamped Binary Evidence + Claims + L1/L2 Prose + Isolated Shadow"| EVT_DB

    GATE --> UI_PROJ
    EVT_DB -->|"Approved Events, Claims & Prose Only"| UI_PROJ
    UI_PROJ -->|"Safe Report Payload (Zero Shadow / Zero M3)"| UI_OUT
    UI_PROJ -.->|"Future Solo-Rehearsal Stream"| ADD_LIVE
```

### Deployment Topology Comparison (3-Tier Simplification)

| Layer | Tier 1: Core MVP (Simplified) | Part 5 Prototype (Original Spec) | Full v1.0 Target (§4.4) |
| :--- | :--- | :--- | :--- |
| **User Intake** | Drop video + optional PDF + optional 1-line objective/rubric (**zero manual timestamps**; auto-infers deck vs no-deck) | Video upload + optional PDF + **user-typed slide times** + manual talk-type selection | Web/mobile `MediaRecorder` (post-upload) + file upload + optional PDF + auto slide sync / optional clicker log |
| **Execution** | Single Python app (FastAPI) + background thread (3 core local analyzers + optional plug-in add-ons) | Single Python app (FastAPI/Streamlit) + background thread (1 talk at a time) | Next.js + FastAPI + Celery / cloud async task queue, re-runnable workers |
| **Storage & Config** | Local ephemeral folder (auto-delete) + SQLite (`JSON` §4.3) + single YAML file | Local ephemeral folder (auto-delete) + SQLite (`JSON` §4.3) + single YAML file | Object store (S3/GCS, auto-delete) + Postgres (`JSONB`) + YAML/DB config (`config_hash`) |
| **ASR Simplification** | **Unified Verbatim Timestamped ASR** (merges Slot A+B into 1 pass once validated — `TODO-05`) | Separate `faster-whisper` (S1–S2) + verbatim model/API (S3) | Unified or split local/API verbatim ASR + acoustic DSP (`S1–S5`) |
| **Slide Analysis** | **Track A Static Deck (`D1a–D1c`)** on PDF alone; **Track B (`D2`)** optional plug-in via auto audio-to-PDF sync | `D1` density + `D2` overlap via manual timestamps (`D3–D4` deferred) | Track A Static (`D1a–D1c`) + Track B Dynamic (`D2` auto sync); `D3`/`D4` demoted to Low-Prio Non-Graded |
| **AI & Feedback** | Optional 1 Text LLM call (HITL binary objective checklist + claim–delivery timeline + ungraded notes; skipped in Metrics-Only) | 1 Text LLM call (`L1/L2` notes + hidden shadow ratings) | Pluggable Text LLM + optional on-demand `B2` gesture classifier + optional solo-practice live HUD |

---

## 3. Generalized Pluggable Model & Processing Architecture (Unified Core + Plug-Ins)

Every model and tool in the spec is **interchangeable behind a strict I/O contract** (Decision D6 + Part 8 hardening). Where a single validated verbatim ASR engine supplies accurate word timestamps *and* reliable filler preservation, **Slot A and Slot B collapse into one simplified ASR pass**. **Slot E** is split cleanly into **Track A (Static Slide Deck Analyzer — PDF alone)** and **Track B (Optional Dynamic Slide Usage — Video/Audio + PDF)**.

```mermaid
flowchart LR
    subgraph raw["Inputs"]
        RAW_VID["Video / Audio File"]
        RAW_PDF["Optional Slide Deck PDF"]
        RAW_GOAL["Optional Objective / Pasted Rubric"]
    end

    SLOT_0["Slot 0: Media Demuxer & Normalizer (Local Deterministic — e.g. ffmpeg)"]

    subgraph core_models["Core Local Model & Signal Slots (Zero External Egress)"]
        SLOT_AB["Unified Slot A+B (Simplified Core) — Verbatim Timestamped ASR (or Split: Slot A Standard ASR + Slot B Local Verbatim Fine-Tune; BLOCKING TODO-05)"]
        SLOT_C["Slot C: Acoustic & Prosody DSP — Speaker-Normalized F0 Semitones + RMS / Clipping (S4, S5)"]
        SLOT_D["Slot D: Body Landmarker — High-FPS Pose & Hands Core (B1); +Face Deferred (B3, B4, B2 Triggers)"]
        SLOT_E1["Slot E1 (Track A — Static Deck, PDF Alone, ZERO Sync): PDF Layout / Text / Contrast + Optional VLM Assertion-Evidence Check (D1a, D1b, D1c)"]
    end

    subgraph plugin_models["Optional Plug-In & Selective-Egress Slots (Swappable Local or Hosted)"]
        SLOT_B_EXT["Slot B Alt (API Option): Commercial Filler-Flag ASR API (Audio Egress + Consent + Per-Min Cost)"]
        SLOT_E2["Slot E2 (Track B — Dynamic Slide Usage, Optional): Auto Audio-to-PDF DTW Aligner (D2 Redundancy; D4 Drift Helper Only) + Optional Progressive Reveal"]
        SLOT_F["Slot F (Optional / Experimental — Deferred): Multimodal / Video Gesture Classifier on 10s Flagged Clips (B2 Coarse Band)"]
        SLOT_G["Slot G (Pluggable Text LLM — Strict §4.5 Contract): Optional HITL Binary Objective Checklist + Claim Extraction + L1/L2 Ungraded Notes + Hidden Shadow"]
    end

    subgraph hitl["Human-in-the-Loop Gate"]
        HITL_APPROVE["User Edits & Approves Atomic Binary Checklist Before Evaluation (Prevents Unchecked LLM Rubric Drift)"]
    end

    subgraph out_sig["Canonical §4.3 Signals"]
        O_SP["S1-S4 Core (+ S5 v1.0)"]
        O_BD["B1 Core (+ B2-B4 Optional/Low-Prio)"]
        O_DA["Track A Static Deck (D1a-D1c)"]
        O_DB["Track B Dynamic Usage (D2)"]
        O_AI["HITL Binary Checklist Evidence + Claim-Delivery Timeline + Ungraded Notes + Hidden Shadow"]
    end

    RAW_VID --> SLOT_0
    RAW_PDF --> SLOT_E1
    RAW_GOAL --> SLOT_G

    SLOT_0 -->|"Normalized Audio"| SLOT_AB
    SLOT_0 -.->|"Audio (Only if External S3 API)"| SLOT_B_EXT
    SLOT_0 -->|"Normalized Audio"| SLOT_C
    SLOT_0 -->|"High-FPS Frames"| SLOT_D
    SLOT_0 -.->|"Sampled Frames (Optional Reveal / CV)"| SLOT_E2

    SLOT_AB -->|"S1 Pace, S2 Pauses, Local S3 Fillers"| O_SP
    SLOT_B_EXT -.->|"API S3 Fillers"| O_SP
    SLOT_C -->|"S4 Pitch, S5 Loudness"| O_SP

    SLOT_D -->|"B1 Gesture Energy (+ B3/B4)"| O_BD
    SLOT_D -.->|"10s Flagged Movement Clips Only"| SLOT_F
    SLOT_AB -.->|"10s Excerpt"| SLOT_F
    SLOT_F -.->|"Coarse B2 Band"| O_BD

    SLOT_E1 -->|"D1a Density, D1b Assertion-Evidence, D1c Readability"| O_DA
    SLOT_E1 -.->|"Extracted Slide Text"| SLOT_E2
    SLOT_AB -.->|"Timestamped Transcript"| SLOT_E2
    SLOT_E2 -.->|"D2 Slide-Reading Overlap"| O_DB

    SLOT_G -->|"Proposed atomic binary items"| HITL_APPROVE
    HITL_APPROVE -->|"Approved checklist"| SLOT_G

    SLOT_AB -->|"Transcript"| SLOT_G
    O_SP --> SLOT_G
    O_BD --> SLOT_G
    O_DA -.-> SLOT_G
    O_DB -.-> SLOT_G
    SLOT_G --> O_AI
```

### Generalized Model Slot Contracts, Swappable Candidates & Hardening Caveats

| Slot | Abstract Role & Contract | Execution Boundary | Swappable Candidates (Examples — Not Locked) | Hardening & Literature Caveats / Blocked Anti-Patterns |
| :--- | :--- | :--- | :--- | :--- |
| **Slot 0** | **Media Demuxer & Normalizer:** Split audio/video, normalize audio, extract frames at configurable FPS | Local deterministic | `ffmpeg`, GStreamer, PyAV | Keeps high-FPS frames available for Slot D landmarks (higher than any LLM sees). |
| **Slot A+B (Unified Option)** | **Unified Verbatim Timestamped ASR (`BLOCKING TODO-05`):** Audio → word-timestamped transcript *preserving* `"um"`/`"uh"` + filler lexicon (`S1`, `S2`, `S3`). *(Can stay split as Slot A Standard ASR + Slot B Verbatim ASR if needed.)* | Local fine-tune **OR** External API (consent + per-min cost) | **Local:** CrisperWhisper 2.0, WhisperD, fine-tuned L2 verbatim Whisper (or split `faster-whisper`/WhisperX/Parakeet + local verbatim) • **API:** ElevenLabs Scribe, MAI-Transcribe, AssemblyAI | **HARD BLOCK (`M3`):** Never use stock Whisper for fillers (`S3`) — keeps only **2–10%** of fillers (3 studies); prompting hits ~41% *with hallucinations*. Nyra vendor benchmark reports ~91–96% F1, but **CrisperWhisper v1 is CC-BY-NC** and **v2.0 license is unverified**; some APIs hallucinate fillers; Google/AWS/Azure & Filipino English unverified → validate **precision AND recall** on 150–400 local fillers (20–30 speakers). Metrics-Only Mode requires a local model. |
| **Slot C** | **Acoustic & Prosody DSP:** Audio → speaker-normalized F₀ (semitones) & RMS/clipping (`S4`, `S5`) | Local deterministic | Praat/`parselmouth` + `librosa`, openSMILE, pyworld | Fast, reproducible, zero external egress. `S4` has E2 support (Tanveer TED prosody). |
| **Slot D** | **Body Landmarker:** High-FPS frames → Pose & Hands wrist-motion energy (`B1` Core); optional Face landmarks deferred (`B3`, `B4`, `B2` triggers) | Local CV model | MediaPipe Pose/Hand (/Face), RTMPose/MMPose, DWPose | **Core MVP / Prototype use Pose & Hands only.** Test occlusion, podiums, low-res, side angles (`TODO-12`). **Hard ban:** zero face recognition, identity, demographic, or emotion inference. |
| **Slot E1 (Track A — Static)** | **Static Slide Deck Analyzer (PDF Alone, Zero Video Sync):** PDF → `D1a` text density/clutter, `D1c` contrast/readability (deterministic) + optional `D1b` Assertion-Evidence / visual-to-text structure | Local PDF/layout + optional local/hosted VLM | `PyMuPDF` + layout/WCAG contrast heuristics + optional swappable VLM (per LecEval / SLATE / PresentBench binary checklists) | **VLM-SlideEval (Microsoft, 2025) caveat:** VLMs work well for slide element/layout extraction, but still struggle with **cross-slide narrative coherence** → keep `D1b` Experimental until validated. |
| **Slot E2 (Track B — Dynamic)** | **Optional Dynamic Slide-Usage Aligner (Video/Audio + PDF):** Auto audio-to-PDF DTW alignment → `D2` slide-reading overlap + optional cumulative visual reveal | Local (Deck talks only) | DTW text/embedding aligner + optional CV/pHash/`CLIP`/`SigLIP` + optional frame-diff reveal check (Ito & Ichikawa) | **Zero manual timestamps required.** Confirm audio+PDF DTW works when classroom slides are barely visible (`TODO-16`). `D4` drift is a **sync helper only**, never a speaker grade. |
| **Slot F (Optional / Exp)** | **On-Demand Gesture Classifier (Deferred from MVP; `TODO-13`):** 10s movement clip + excerpt → `illustrator` vs `other` (`B2`) | Pluggable (Local video model OR Hosted Multimodal LLM) | Multimodal LLM (Gemini 1.5 Pro precedent: .80 acc / .81 F1; human $\kappa = .74$) **OR** local trained video model (Hegde et al. 2026: 75.8%) | **Pose-only fails badly.** Illustrators are only **6.5%** of movements → coarse band only after precision audit. Decide if pointing counts; Cascio Rizzo Web Appendix A P/R still unverified. |
| **Slot G (Optional Plug-In)** | **Text Reasoning LLM (Decision D6 — Strict §4.5 Contract):** Transcript + metrics JSON + approved HITL binary checklist → timestamped *"Observed / Not clearly observed"* + key claim timestamps + ungraded `L1`/`L2` prose + hidden shadow 0–4 | Pluggable (Hosted cheap text tier OR Self-hosted open weights; bypassed in Metrics-Only) | Any structured-JSON LLM (OpenAI, Anthropic, Gemini, Prometheus 2 / self-hosted open weights) | **HITL binary checklists** (Prometheus 2 / AutoRubric / PresentBench) beat zero-shot Likert scores, which suffer **verbosity bias** (penalizing raw ASR disfluencies), **leniency**, **self-preference**, **position bias**, and **prompt fragility**. Never render a numeric grade; pin model/prompt/params per run. |

---

## 4. Research-Backed Grading, Split Slide Tracks, HITL Checklist & 3-Tier Priority Gating

The system outputs an **evidence-labeled practice profile — never a composite grade** (Decision D2), structured into **3 explicit Priority Tiers** backed by verified research:

1. **Human Reliability Ceiling (ETS RR-15-36 Table 5 ICCs, corrected in v1.1; 17 speakers, 4 tasks, 5 raters [2 expert, 3 non-expert]):** Vocal `.75` (unweighted $\kappa = .21$ — proving statistic choice matters!), Visual Aids `.65`, Nonverbal `.64` (v1.1 restored) sit in the low-inference band. Structure (`Intro .47`, `Org .50`, `Conclusion .50`, `Audience .51`) is moderate; Word Choice (`.41`) and Persuasion (`.23`, $\kappa = .12$) fail human agreement. Holistic reliability is only `.63`.
2. **Pluggable Rubric Skeleton (`P0 TODO-01`):** Primary is **PSCR** (Schreiber et al., 2012; 11 items, 0–4; original ICCs `.54–.93` informative / `.37–.88` persuasive on 45 speeches — *secondary citation via ETS review; 2012 full text paywalled*) + **PSCR+** (Blevins et al., 2025; +10 nonverbal items, 4 raters / 4 speeches), requiring written permission (© Lisa Schreiber). Workable fallback: **NCA Competent Speaker Form** (ERIC free, 8 items, `.92` pooled across 12 expert raters / 12 speeches — *confirm NCA license terms first*) + **Tübingen Instrument (TIP)** nonverbal items 10–15 (22 items, 14–15 with ICC `> .60`; automated $r = .61$). *No validated rubric for Purposive Communication was found → local reliability check required before class use.*
3. **Split Slide Grading Evidence (Track A vs Track B):**
   - **Track A (Static Slide Deck — PDF alone, zero sync):** **Garner & Alley (2013)** controlled study ($N \approx 110\text{–}111$ engineering students) proved **Assertion-Evidence** slides (concise full-sentence takeaway headline + visual evidence) beat bullet walls on comprehension, cognitive load, and 1-week recall (`E1` for learning/technical talks; caveat: learning outcomes, not sales persuasion). Reinforced by **Mayer CTML** (`E3`: Coherence, Signaling, Redundancy, Spatial Contiguity), **LecEval** (2025), **SLATE** (2025/2026), **VLM-SlideEval** (2025), and **PresentBench** (2026 — binary checklists beat 1–5 scales).
   - **Track B (Dynamic Slide Usage — Video + PDF, graded separately):** **Mayer Redundancy (`E3`)** for `D2` Slide-Reading Overlap + emerging **Ito & Ichikawa** cumulative visual reveal (`Experimental`).
4. **Optional Goal-Conditioned HITL Checklist + Claim–Delivery Timeline (vs Unproven Synergy Scores):** Grounded in **Prometheus 2**, **AutoRubric**, **PresentBench** (HITL decomposed binary checklists), and **Wachsmuth et al. (2017)** (observable claim–evidence cogency vs unratable rhetorical persuasiveness). Because **MARQ/DBATES** (Hasan et al., EMNLP 2021: 81.91% binary competitive debate accuracy, 22.7% error reduction) does not generalize to custom classroom rubrics, automated synergy scoring is **Low Priority / Phase 2 Research** — instead, the UI visually overlays detected key claims onto the pitch/pause/gesture timelines so the *speaker* inspects how delivery reinforced key arguments.
5. **Two-Axis Gating (§3.2 & §3.6 4 Rules + `M2` Nuance):** Every metric requires (1) Evidence Tier `E1–E4`, (2) Status `M1` or `M2` (never `M3`), (3) strict §3.6 Rule 3 routing `M2` items under **Experimental**, and (4) **Rule 4 storing validation results alongside `pipeline_version`**. *(Nuance: All v1.0 metrics start at `M2`. While strict §3.6 Rule 3 gates `M2` into Experimental, the Part 5 Prototype and §4.3 example JSON `"metric": "S1", "measurement_status": "M2", "display": "measured"` preview mature deterministic low-inference counts in Measured while still displaying their `M2` badge until V1 promotes them to `M1`.)*

```mermaid
flowchart LR
    subgraph research["1. Empirical Research Anchors"]
        R_ETS["Delivery Reliability (ETS Table 5 ICCs): Vocal .75 (k=.21), Visual Aids .65, Nonverbal .64 | Moderate: Org .50, Aud .51, Intro/Conc .47-.50, Support (unscored) | Low: Word Choice .41, Persuasion .23 (k=.12)"]
        R_DECK["Static Deck vs Dynamic Usage: Garner & Alley (2013) Assertion-Evidence (E1 learning) + Mayer CTML (E3) + LecEval/SLATE/PresentBench | Dynamic: Mayer Redundancy (E3) + Ito & Ichikawa (Exp)"]
        R_GOAL["Goal Checklists & Argument Structure: Prometheus 2 / AutoRubric / PresentBench (HITL Binary Checklists) + Wachsmuth (2017) Claim-Evidence | MARQ (2021) Debate-Only Synergy (Phase 2)"]
        R_NO["Out of Scope / Actively Unbacked: Holistic Grade (.63), D3 Time/Slide (no study), D4 Drift (sync helper only), L2 Persuasion (.23), Topic, Props, LIWC, Demographics, Emotion, Leaderboards"]
    end

    subgraph rub["2. Pluggable Rubric & Optional User Objective"]
        R_BASE["Base Rubric (P0 TODO-01): PSCR (11 items, 0-4; Permission Req.) + PSCR+ | Fallback: NCA Competent Speaker (8 items, .92) + TIP Items 10-15 (r ~ .6)"]
        R_USER["Optional User Objective / Teacher Rubric -> LLM Drafts Atomic Binary Items -> User Edits & Approves (HITL)"]
    end

    subgraph tiers["3. Priority Tier & Two-Axis Gating (§3.2, §3.6 4 Rules)"]
        T1["TIER 1 — CORE MVP (Low-Inference, High Feasibility): S1 Pace, S2 Pauses, S3 Fillers (once TODO-05 passes), S4 Pitch, B1 Gestures, D1a/D1c Static Deck"]
        T2["TIER 2 — OPTIONAL ADD-ONS (Experimental / Plug-In): D1b Assertion-Evidence, D2 Dynamic Overlap, HITL Binary Checklist + Claim-Delivery Timeline, Solo Live Scaffolding, S5, B2, B3, Progressive Reveal"]
        T3["TIER 3 — LOW PRIO / NON-GRADED BACKLOG: D3 Dwell Time, D4 Sync Drift, L1 Likert Score (notes+shadow only), L2 Persuasion, B4 Posture, MARQ Synergy Score, TED Percentiles"]
        M_GATE{"Axis 2 Status Check: M1 Validated | M2 Unvalidated (v1.0 Start) | M3 Unreliable"}
    end

    subgraph profile["4. Evidence-Labeled Practice Profile (§3.1 & §3.7 — Zero Composite Grade)"]
        Z1["MEASURED (Shown) — Deterministic Core Signals w/ Timestamps, Raw Values, E1-E4 & M1/M2 Badges (Includes Static Deck D1a/D1c)"]
        Z2["EXPERIMENTAL (Shown, Labeled) — M2 Unvalidated Detectors, Dynamic Track B (D2), Static D1b & Coarse Bands (S3, B2, B3)"]
        Z3["GOAL CHECKLIST & OBSERVATIONS (Shown, 'AI-Assisted, Unvalidated') — Approved Binary 'Observed / Not Clearly Observed' + Claim-Delivery Timeline + Optional L1/L2 Prose (Zero Score)"]
        Z4["SHADOW RATINGS (HIDDEN — DB Only) — L1 Moderate-ICC 0-4 (Anchored on Org) + B4 Posture for Offline V3"]
        Z5["'WHAT WE DID NOT ASSESS' (Always Shown) — Holistic Grade, Persuasion Score, Synergy Score, Topic, Props, LIWC, Demographics, D3/D4 Non-Graded Notice"]
        DROP["HARD BLOCKED (M3) — Never Rendered (e.g. Stock Whisper Fillers)"]
    end

    R_ETS --> R_BASE
    R_DECK --> R_BASE
    R_GOAL --> R_USER

    R_BASE --> T1
    R_BASE --> T2
    R_USER --> T2
    R_NO --> T3

    T1 --> M_GATE
    T2 --> M_GATE
    T3 -->|"L1 Shadow & B4 Only"| Z4
    T3 -->|"Never Graded / Explicitly Excluded"| Z5

    M_GATE -->|"M1 (or M2 Core Preview w/ M2 Badge)"| Z1
    M_GATE -->|"M2 Strict §3.6 Rule 3 / Optional Experimental"| Z2
    M_GATE -->|"HITL Approved Binary Checklist & AI Prose"| Z3
    M_GATE -->|"M3 Unreliable"| DROP
```

### Complete 3-Tier Metric & Feature Catalogue (Priority + Evidence + Treatment)

| ID | Metric / Feature | Priority Tier | Evidence Tier | Treatment (Hardened) | Research Backing & Caveats |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **S1** | Speaking pace & variation | **Core MVP** | `E4` (targets contested) | **Measured** (flag config extremes only; no target) | Miller et al. (1976); cite 120–180 WPM only as E4 textbook norm, never a target. |
| **S2** | Pause profile | **Core MVP** | `E4` | **Measured** (descriptive only) | Inter-word gap counts & length distribution; zero judgment. |
| **S3** | Filler-word rate | **Core MVP** *(blocked on TODO-05)* | `E4` (impact) | **Experimental** until validated (`TODO-05`) | **BLOCKING:** Never use stock Whisper (`M3`, keeps 2–10%). Validate verbatim engine P & R on 150–400 local fillers incl. Filipino English. Never claim tool reduces fillers. |
| **S4** | Pitch variation (F₀) | **Core MVP** | `E2` (Tanveer TED) | **Measured** (raw semitones) | Tanveer et al. (2019; 2,231 talks, AUC .83 vs .78). Raw values first; TED percentiles deferred (`TODO-06`/`TODO-14`). |
| **B1** | Gesture activity timeline | **Core MVP** | `E2` (energy) / `E4` (target) | **Measured** (Proto: Experimental; descriptive, no target) | Upgraded `E4 → E2` in v1.1 (Cascio Rizzo TED link; MediaPipe hand motion $r = .74$). Pose & Hands only in Core MVP. |
| **D1a** | **Track A (Static):** Slide text density / clutter | **Core MVP** *(PDF optional)* | `E3` (Mayer) / `E1` (A-E clutter) | **Measured** (deterministic, PDF alone) | Word count & text-wall clutter per slide; zero video sync needed. |
| **D1c** | **Track A (Static):** Contrast & readability | **Core MVP** *(PDF optional)* | `E3` (CTML / WCAG) | **Measured** (deterministic, PDF alone) | Deterministic contrast/font-size/clutter readability heuristics (SLATE / Mayer Coherence). |
| **D1b** | **Track A (Static):** Visual-to-text / Assertion-Evidence | **Optional / Experimental** | `E1` (Garner & Alley learning) | **Experimental** (PDF alone; learning caveat) | Garner & Alley (2013; $N \approx 110\text{–}111$): takeaway headline + visual evidence beats bullet walls on learning & 1-week recall (not persuasive pitches). VLM-SlideEval (2025) notes VLMs struggle on cross-slide narrative. |
| **D2** | **Track B (Dynamic):** Slide-reading overlap | **Optional / Experimental** | `E3` (Mayer Redundancy) | **Experimental / Measured** (auto audio-to-PDF sync) | Graded **separately** from static deck design! Auto DTW alignment removes manual timestamp friction (`TODO-16`); carry Mayer learning-vs-persuasion caveat. |
| **G-CHK** | **Goal-Conditioned HITL Binary Checklist + Claim–Delivery Timeline** | **Optional / Experimental** | `E2` (HITL binary > zero-shot) / `E3` (Wachsmuth) | **AI-Assisted Checklist** (*"Observed / Not clearly observed"*, zero score) | User enters objective/rubric → approves atomic binary items (Prometheus 2 / AutoRubric / PresentBench) → timestamped evidence + claim overlay on pitch/pause/gesture timeline. Avoids LLM verbosity/leniency bias. |
| **LIVE** | **Solo-Practice Live Scaffolding** | **Optional / Future** | `E2/Mixed` (solo); `E4/Contraindicated` (live audience) | **Deferred Add-On** (1 cue + cooldown, solo only) | Rhema (2015), Logue (2015), Presentation Trainer (2016), Chollet et al. (2021), 2023–2025 VR/AR studies: live cues aid solo micro-habits but break flow vs delayed feedback. |
| **S5** | Loudness & audibility | **Optional / v1.0** | `E4` | **Measured** (clipping/low-level flags only) | Descriptive extreme flags only (deferred from MVP/Prototype). |
| **B2** | Illustrative-gesture share | **Optional / Experimental** | `E1` (construct) | **Experimental** (coarse band only; `TODO-13`) | Cascio Rizzo et al. (2025): only 6.5% of movements → check in-house precision & pointing rule first. |
| **B3** | Facing-the-audience proxy | **Optional / Experimental** | `E2 / E4` | **Experimental** (head orientation only) | Explicitly **not** true gaze tracking; requires Face landmarker (deferred from MVP). |
| **REV** | **Track B (Dynamic):** Cumulative visual reveal | **Optional / Experimental** | `E2` (Ito & Ichikawa) | **Experimental** (future animation/frame-diff check) | Gradual element reveal synced with narration guided gaze & improved comprehension. |
| **L1** | Structure & clarity (intro/org/conclusion) | **Low Prio — Not Graded** *(Optional Notes)* | `Unvalidated` (ETS ICC `.47–.50`) | **Optional Ungraded Prose + Hidden V3 Shadow Only** | Zero-shot LLM Likert scores deviate ~1 rubric point & show verbosity/leniency bias; anchor hidden shadow on Organization (`.50`). |
| **D3** | Time per slide (dwell) | **Low Prio — Not Graded** | `E4` (zero supporting studies) | **Descriptive timeline only** (relative to speaker median) | Confirmed no study links uniform sec/slide to quality (title `<30s` vs data 3–5 min); remove all fixed bands (`10/20/30`, `12–60s`; `TODO-20`). |
| **D4** | Speech-to-slide drift | **Low Prio — Not Graded** | `None found` | **Sync helper only (under-the-hood)** | Studied purely as technical DTW sync; good speakers skip slides or handle Q&A — never a speaker grade. |
| **L2** | Persuasion & word choice | **Low Prio — Not Graded** | `Low reliability` (ETS `.41` / `.23`) | **NEVER grade** (optional ungraded notes at most, or omit) | Research actively argues against scoring (Persuasion ICC `.23`, unweighted $\kappa = .12$). |
| **B4** | Posture & swaying | **Low Prio — Not Graded** | `E4` (ad hoc rules) | **Hidden Shadow / Deferred** | Prior tool rules were ad hoc. |
| **SYN** | **Automated Argument–Delivery Synergy Score** | **Low Prio — Not Graded** *(Phase 2 Research)* | `E2` (debate-only precedent) | **Not Graded** (use Claim–Delivery Timeline instead) | MARQ/DBATES (Hasan et al., EMNLP 2021: 81.91% binary debate acc, 22.7% error reduction) does not generalize to custom classroom rubrics. |

> [!TIP]
> **Mandatory Report Wording Rules (§3.7) & Human-Ceiling Benchmarks:**
> - **Pattern:** Report what happened (*"pitch varied by X semitones"*) → state research context → leave decision to speaker (*"Whether it matters for your audience is your call."*).
> - **Prohibited copy:** No *"good/bad/poor"* on `E3`/`E4`; no *"aim for N WPM"* targets; never claim the tool makes speakers better or reduces fillers; mandatory *"AI-written / AI-assisted, unvalidated"* badge on all LLM observations and HITL checklist outputs.
> - **Human-ceiling target (Principle 3):** Wörtwein et al. (2015) model-vs-expert $r = .745$ (multimodal > unimodal; earlier `.62 vs .65` claim not found); TIP automated nonverbal $r = .61$ → treat **$r \approx 0.6$** as a realistic ceiling for delivery metrics.

---

## 5. Offline Validation, Instructor Session & Metric Promotion Loop (V1–V5)

Every detector starts at **`M2`**. Promotions to **`M1`**, revealing any hidden **Shadow Rating**, or promoting optional add-ons (`D1b` Assertion-Evidence, HITL checklist templates) require human-grounded validation — never circular tool-only evaluation. Every reported agreement figure **must name both `ICC(2,k)` (headline) and quadratic-weighted $\kappa$**.

```mermaid
flowchart TD
    subgraph sources["Validation Datasets & Human Benchmarks (P0 TODO-09)"]
        DS_INST["Part 5 Instructor Session — 5-10 Consented Class Talks Scored w/ Usual Rubric FIRST, Then Report & Checklist Review"]
        DS_CLASS["Local Pilot Set — 30 Talks, 3 Raters/Clip (Min 1 Instructor + 3 Anchor Clips; Report Expert vs Non-Expert Separately)"]
        DS_SOPH["SOPHIAS Dataset (2026) — 50 Classroom Talks w/ Slides, Clicker Logs & Teacher/Peer Rubrics (Controlled DUA)"]
        DS_TAN["Tanveer TED Dataset — 2,231 Talks, Transcripts & Prosody (Public; Check TED ToU in TODO-14 Before Ref Set)"]
        DS_CHOL["Chollet Corpus + OpenOPAF — Audio-Visual Expert Ratings & Open-Source Feedback Baseline"]
        DS_FIL["Local Filler Set (P0 TODO-05) — 150-400 Hand-Labeled Fillers, 20-30 Speakers incl. Filipino English"]
        DS_SLIDE["Static Slide Benchmark — PresentBench Binary Checklist Paradigm + Local Annotated Decks (for Track A D1b)"]
    end

    subgraph protocol["Validation Checks (Part 3 & §5)"]
        V1["V1: Detector Accuracy — Compare S1-S4, B1-B2, D1a-D1c, D2 vs Hand Annotations (10-Clip Pilot First; Precision & Recall for S3)"]
        V2["V2: Rubric Agreement — Compute Human-Human ICC(2,k) & Quadratic-Weighted Kappa Ceiling; Correlate Features (Target r ~ 0.6)"]
        V3["V3: Shadow & HITL Checklist Audit — Compare Hidden L1 0-4 & Approved Binary Checklist Agreement vs Human Raters (Check Verbosity/Leniency Bias)"]
        V4["V4: Report Comprehension — 5-8 Students Read Own Report & Explain Evidence/Experimental/AI-Assisted Labels in Own Words"]
        V5["V5: Bias & Accent Audit — Compare Metric Distributions Across Consented Speaker Groups & L2/Noisy Audio (Chattoraj et al. 2020 Caution)"]
    end

    subgraph gates["Governance & Promotion Gates"]
        G1{"V1 Gate (TODO-03): Within 10% of Human on 8/10 Clips & Clean S3 Precision/Recall?"}
        G3{"V3 Gate (TODO-08): LLM-vs-Human >= Human-vs-Human ICC / Weighted Kappa on Same Clips?"}
        G4{"V4 & V5 Clean: Labels Understood Fairly & No Systematic Group Disparity?"}
    end

    subgraph outcomes["Versioned State Transitions (Stored w/ pipeline_version & config_hash)"]
        PROM_M1["Promote Detector: M2 -> M1 (Stored per §3.6 Rule 4; Eligible for Validated Measured)"]
        HOLD_M3["Hold as M2 Experimental or Block as M3"]
        REVEAL_SH["Optional Professor-Approved Reveal of Specific Shadow Dimension or Validated Checklist Template"]
        HIDE_SH["Keep Shadow Rating Permanently Hidden"]
        TUNE["Refine YAML Thresholds (TODO-07), Drop Weak E4 Metrics (TODO-04), Tighten §3.7 Copy & Caveats"]
    end

    DS_INST -->|"Feeds TODO-03, TODO-04, TODO-07"| TUNE
    DS_CLASS --> V1
    DS_CLASS --> V2
    DS_CLASS --> V3
    DS_SOPH --> V1
    DS_SOPH --> V2
    DS_TAN --> V2
    DS_CHOL --> V2
    DS_FIL --> V1
    DS_SLIDE --> V1

    V1 --> G1
    G1 -->|"Pass"| PROM_M1
    G1 -->|"Fail"| HOLD_M3

    V2 -->|"Establishes Human Ceiling"| G3
    V3 --> G3
    G3 -->|"Meets Ceiling"| REVEAL_SH
    G3 -->|"Below Ceiling"| HIDE_SH

    V4 --> G4
    V5 --> G4
    G4 -->|"Findings"| TUNE
    TUNE -.->|"Re-score offline against persisted §4.3 raw features without re-recording"| V1
```

---

## 6. Canonical Event Payload (§4.3), HITL Checklist & LLM Contract (§4.5) Data-Boundary Flow

This diagram captures **end-to-end data governance**: ephemeral server media is purged after extraction (`TODO-02`), the **HITL Binary Checklist** requires explicit user approval before evaluation, the **§4.5 LLM Contract** blocks invented numbers or numeric grades, and the **UI Projection Firewall** strictly strips `shadow_ratings[]`, `M3` items, and `B4` before rendering or streaming to any consumer.

```mermaid
flowchart LR
    subgraph ephem["1. Ephemeral Media Zone (Server Storage)"]
        RAW["Uploaded / Recorded Video + Audio"]
        PURGE["Default Retention Purge (TODO-02) — Delete Raw Server Media After Local Extraction"]
    end

    subgraph canon["2. Canonical Event Store (§4.3 JSON Record — Persisted)"]
        HDR["Run Provenance Header: session_id, pipeline_version, config_hash, talk_type, context, objective_mode"]
        EVTS["events[] Array: id, metric, t_start, t_end, value, evidence_tier (E1-E4), measurement_status (M1-M3), priority_tier, display, caveat_key + Static Deck Track A"]
        VAL_LOG["Validation Registry (§3.6 Rule 4): Detector V1 Precision/Recall Bound to pipeline_version"]
        CHK_REC["Optional HITL Checklist Record: user_approved_criteria[], binary evidence ('observed' / 'not_clearly_observed'), claim_timestamps[] (Zero Numeric Score)"]
        SHAD["Isolated shadow_ratings[] Field: dimension, rating_0_4, model, prompt_version, pinned params (+ Hidden B4 Posture)"]
    end

    subgraph llm_box["3. Strict LLM Contract & HITL Boundary (§4.5 — Bypassed in Metrics-Only Mode)"]
        HITL_STEP["Optional HITL Gate: User Edits & Approves Atomic Binary Criteria Drafted from Objective/Rubric"]
        LLM_IN["Allowed Input Filter: Clean Transcript + Gated Metrics JSON + Slide Timeline + Approved Criteria (+ Selected Media ONLY on Explicit Request)"]
        LLM_RUN["Pluggable LLM Execution (Model, Prompt Version & Params Pinned per Run)"]
        LLM_VAL["JSON Schema & Policy Validator — Rejects Missing Timestamps, Invented Numbers/Quotes, Composite/Synergy Scores, or Good/Bad on E3-E4"]
    end

    subgraph firewall["4. UI Projection & Privacy Firewall"]
        STRIP["Strict Projection Rules: Drop measurement_status == M3, Drop shadow_ratings[], Drop Hidden B4, Attach §3.7 Caveats & 'AI-Assisted, Unvalidated' Tags"]
        CO_OCCUR["Join Claim Timestamps w/ Pitch/Pause/Gesture Events -> Visual Claim-Delivery Co-Occurrence Timeline (No Synergy Score)"]
        EX_BOX["Append Context-Aware 'What We Did Not Assess' Manifest (Includes D3/D4 Non-Graded & No Overall Grade Notice)"]
    end

    subgraph consumers["5. Decoupled Delivery & Research Consumers (Principle 6)"]
        REP_UI["Post-Upload Report UI — Clickable Timeline + Claim Overlay + Measured + Static Deck + Experimental + HITL Checklist + Exclusions"]
        FUT_UI["Future Solo-Practice Live Scaffolding — Minimal 1-Cue Solo HUD (Never Live Audience)"]
        OFF_VAL["Offline Research & Professor Review (V1-V5) — Re-Runs Thresholds, Checklist & Shadow Comparisons Without Re-Recording"]
    end

    RAW -->|"Core Analyzers extract features"| EVTS
    RAW --> PURGE

    HDR --- EVTS
    HDR --- VAL_LOG
    HDR --- CHK_REC
    HDR --- SHAD

    HITL_STEP -->|"Approved atomic criteria"| LLM_IN
    EVTS -->|"Gated summary only"| LLM_IN
    LLM_IN --> LLM_RUN
    LLM_RUN --> LLM_VAL
    LLM_VAL -->|"Validated binary evidence + claims"| CHK_REC
    LLM_VAL -->|"Validated ungraded L1/L2 prose"| EVTS
    LLM_VAL -->|"0-4 High-Inference Ratings (Never Rendered)"| SHAD

    EVTS --> STRIP
    VAL_LOG --> STRIP
    CHK_REC --> STRIP
    STRIP --> CO_OCCUR
    CO_OCCUR --> EX_BOX
    EX_BOX --> REP_UI
    EX_BOX -.-> FUT_UI

    EVTS -->|"Raw features + provenance"| OFF_VAL
    CHK_REC -->|"Approved binary audit (V3/V4)"| OFF_VAL
    SHAD -->|"Hidden LLM 0-4 vs human raters (V3)"| OFF_VAL
```
