# System Flow & Pluggable Model Slots (Diagrams 1–3)

> **Navigation:** [README](../../README.md) · [Grading & Data](./grading-and-data.md) · [Research References](../research/references.md) · [Blockers](../specs/blockers.md) · [Test Videos](../specs/test-videos.md)

This document covers **how inputs enter the system, how framing and privacy routing work, how the 3-tier pipeline processes a talk, and how every AI/ML model sits behind a swappable slot contract (`Slot 0`–`Slot G`)**.

---

## Plain-English Summary: How Your Files Move

- **One PDF uploaded once (zero manual timestamps):** Drop a pre-recorded video plus an optional slide deck PDF (and an optional goal, or a pasted or attached teacher rubric as .txt, .md or .pdf). A rubric file is read on this computer and never kept, and its text goes into an editable box; it is a separate optional text source that never feeds Track A or Track B. That single slide PDF auto-infers `Deck-Based` vs. `No-Deck` (with a 1-click `Props / Demo / Mixed` speech-only override) and feeds two separate tracks: **Track A** checks the slides by themselves (clutter, font size, contrast — no video sync needed), and optional **Track B** auto-aligns your voice to that same PDF to check whether you read slides word-for-word.
- **Slides-in-video without a PDF:** If slides appear inside your video but you did not upload a PDF, MVP cleanly runs Speech + Body (if visible), skips Track A/B instead of guessing, and displays a gentle, non-blocking hint (*"Have your slide PDF? Drop it for slide feedback"*). An optional Tier 2 clean screen-share OCR module stays strictly **`M2` Experimental** and is disabled on live whiteboards and coding demos (angled classroom projectors also carry glare and occlusion limits; see [blockers.md](../specs/blockers.md)).
- **Auto Framing Gate (`Slot D`):** Real talks come in every camera setup — stage, podium, greenscreen/cutout over slides, tiny corner PiP webcam, or screen-only voiceover. Before running gesture tracking (`B1`), `Slot D` runs a deterministic upper-body and wrist visibility check (threshold stored in `app/config/thresholds.yaml`): visible hands run `B1` normally (validating chroma/occlusion edges on [test-videos.md](../specs/test-videos.md)), while cropped corner webcams, head-only crops, and screen-only voiceovers **auto-skip `B1`** (never emitting fake `"0 gestures"`) and log the reason in *"What We Did Not Assess."*
- **Why post-upload is core (and where live cues fit):** Peer-reviewed HCI and VR/AR studies — Rhema ([Tanveer et al., 2015](../research/references.md)), Logue ([Damian et al., 2015](../research/references.md)), Presentation Trainer ([Schneider et al., 2016](../research/references.md)), [Chollet et al. (2021)](../research/references.md), [Ochoa & Dominguez (2020)](../research/references.md), and 2023–2025 VR/AR live-vs-delayed studies — show live alerts split attention and disrupt flow unless ultra-sparse, while post-upload feedback produces stronger, more stable improvement. Post-upload is therefore **Core (`E2`)**, while during-recording coaching is a future optional **Solo-Practice Scaffolding** add-on (1 minimal cue + cooldown in solo rehearsal only; `E4/Contraindicated` in front of a live audience).

---

## Diagram 1 — Zero-Friction Intake, Framing Gate & Privacy Routing

```mermaid
flowchart TD
    subgraph capture["1. Capture Modes"]
        IN_UP["Core Default: Drop Pre-Recorded Video"]
        IN_REC["Scale-Out Option: In-App Recorder (Submits Post-Upload)"]
        IN_LIVE["Future Add-On: Solo-Practice Live HUD (1 Cue + Cooldown; Solo Only)"]
    end

    subgraph optional_in["2. Companion Inputs & Auto-Inferred Context"]
        IN_PDF["Opt 1 Slide PDF (Uploaded Once for Track A + B; Zero Manual Timestamps)"]
        IN_GOAL["Opt Goal or Pasted or Attached Rubric - txt, md, pdf read locally, never kept (Triggers HITL Binary Checklist)"]
        CTX_TYPE["Auto-Infer Talk Type: Deck-Based vs No-Deck (1-Click Props/Demo Override)"]
        CTX_META["Opt Setting (Class / Pitch / Lab) & Language (English Only; Fil-Eng Unverified)"]
    end

    subgraph privacy["3. Consent, Privacy & Retention Gate (§4.6)"]
        CONSENT["Explicit Consent Screen (Discloses External LLM / ASR Egress)"]
        RET["Default Auto-Delete Raw Video & Audio After Local Extraction"]
        BAN["Hard Bans: No Face ID, Demographics, Emotion, LIWC, or Leaderboards"]
        MODE_STD["Standard Mode: Local Core + Optional AI Plug-Ins"]
        MODE_LOC["Metrics-Only Mode: no AI or filler-service calls (MediaPipe usage statistics still sent)"]
    end

    subgraph dispatch["4. Local Analyzer Dispatch"]
        W_DECK["Deck-Based (PDF): Speech + Body Gate + Track A (+ Opt Track B)"]
        W_VOICE["No-Deck / Slides-in-Video w/o PDF: Speech + Body Gate + Gentle PDF Hint"]
        W_PROPS["Props / Demo / Mixed (Override): Speech Only (Zero Visual Grading)"]
    end

    subgraph framing["5. Slot D Auto Framing Gate (thresholds.yaml)"]
        FRAME_GATE{"Upper Body & Wrists Visible?"}
        B1_RUN["Yes (Stage, Podium, or Cutout w/ Hands) -> Run B1 Gesture Timeline"]
        B1_SKIP["No (Cropped PiP, Head-Only, Screen-Only) -> Auto-Skip B1 + Log Exclusion"]
    end

    subgraph ai_disp["6. Optional AI Dispatch"]
        AI_ON["Slot G LLM Enabled: HITL Checklist + Claims + Ungraded Notes"]
        AI_OFF["External AI Bypassed: Local Measured, Experimental & Exclusions Only"]
    end

    IN_UP --> CONSENT
    IN_REC --> CONSENT
    IN_LIVE -.->|"Consumes §4.3 events (solo only)"| LIVE_HUD["Minimal 1-Cue Solo HUD (Never Live Audience)"]

    IN_PDF --> CTX_TYPE
    IN_PDF --> CONSENT
    IN_GOAL --> CONSENT
    CTX_TYPE --> CONSENT
    CTX_META --> CONSENT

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

    W_DECK --> FRAME_GATE
    W_VOICE --> FRAME_GATE
    FRAME_GATE -->|"Visible"| B1_RUN
    FRAME_GATE -->|"Hidden / Cropped"| B1_SKIP
```

---

## Diagram 2 — 3-Tier Simplified Pipeline & Data Flow

Analysis is decoupled from delivery so the **Core MVP** stays a single, simple Python service (`FastAPI` + background worker + SQLite JSON + `app/config/thresholds.yaml`), while optional Tier 2 add-ons and future scale-out drop in without changing canonical §4.3 schemas.

```mermaid
flowchart LR
    subgraph client["1. Client"]
        UI_IN["Upload Video + Opt 1 PDF + Opt Goal + Consent"]
        UI_OUT["Report UI: Player + Timeline + Claim Overlay + Evidence Profile"]
    end

    subgraph orch["2. Orchestration & Media Prep"]
        API["FastAPI Intake & Auto-Router (MVP Single Service / Opt Async Queue)"]
        EPHEM["Ephemeral Media Store (Auto-Deleted After Local Extraction)"]
        DEMUX["Slot 0 Demuxer (ffmpeg): Normalize Audio + High-FPS Frames"]
    end

    subgraph tier1["3. Tier 1 — Core MVP Local Analyzers"]
        C_SP["1. Speech: Verbatim ASR + Acoustic DSP (S1-S4)"]
        C_BD["2. Body: Pose & Hands + Framing Gate (B1)"]
        C_DA["3. Static Deck Track A: PDF Alone, Zero Sync (D1a, D1c; Exp D1b)"]
    end

    subgraph tier2["4. Tier 2 — Optional Plug-In Add-Ons"]
        P_DB["Dynamic Track B: Auto Audio-to-PDF Sync (D2; Exp Screen OCR)"]
        P_HITL["HITL Binary Checklist + Claim Overlay (Slot G LLM)"]
        P_B2["Deferred Exp: On-Demand B2 Gesture Classifier (Slot F, 10s Clips)"]
        P_LIVE["Future: Solo-Practice 1-Cue Live HUD"]
    end

    subgraph persist["5. Store, Config & Firewall"]
        EVT_DB["§4.3 Event Store (SQLite JSON -> Postgres): Events + Hidden Shadow"]
        CFG["app/config/thresholds.yaml (Thresholds, Caveats, config_hash)"]
        GATE["Two-Axis Gate (E1-E4 x M1-M3)"]
        FW["UI Privacy Firewall (Strip M3, Shadow, B4, D4; Add Exclusions)"]
    end

    UI_IN --> API
    API --> EPHEM
    EPHEM --> DEMUX

    DEMUX -->|"Audio"| C_SP
    DEMUX -->|"High-FPS Frames"| C_BD
    API -->|"Single PDF"| C_DA

    C_SP --> EVT_DB
    C_BD --> EVT_DB
    C_DA --> EVT_DB

    C_SP -.-> P_DB
    C_DA -.-> P_DB
    P_DB -.-> EVT_DB

    C_BD -.->|"10s Flagged Clips"| P_B2
    C_SP -.->|"10s Excerpt"| P_B2
    P_B2 -.-> EVT_DB

    EVT_DB --> GATE
    CFG --> GATE

    GATE -.->|"Standard Mode + Approved Criteria"| P_HITL
    P_HITL -.->|"Binary Evidence, Claims, Prose + Shadow"| EVT_DB

    GATE --> FW
    EVT_DB --> FW
    FW -->|"Safe Payload (overall_score: null)"| UI_OUT
    FW -.->|"Future Solo Stream"| P_LIVE
```

### Deployment Topology (Core MVP vs. Optional Scale-Out)

| Layer | Core MVP (Single Service) | Optional Scale-Out (Full v1.0) |
| :--- | :--- | :--- |
| **Intake** | Drop video + opt 1 PDF + opt goal or pasted/attached rubric (.txt/.md/.pdf, read locally, never kept; zero manual timestamps) | Adds browser/mobile `MediaRecorder` (post-upload) + optional clicker timing log |
| **Compute** | Single Python FastAPI service + background thread | Web frontend (Next.js) + FastAPI + async task queue (Celery / cloud queue) |
| **Storage & Config** | Local ephemeral folder (auto-delete) + SQLite JSON + `thresholds.yaml` (`config_hash`) | Ephemeral object store (S3/GCS, auto-delete) + Postgres `JSONB` + YAML/DB config |
| **Analyzers & AI** | 3 Core Local Analyzers + optional Track B & 1 Text LLM call (bypassed in Metrics-Only) | Adds optional `S5`, `B2`/`B3`, progressive reveal, and solo-only live HUD |

---

## Diagram 3 — Pluggable Model Slots (`Slot 0`–`Slot G`)

Every AI/ML dependency sits behind a strict I/O slot contract (Decision D6) — swappable like LEGO bricks with zero vendor lock-in. When one verbatim ASR engine delivers accurate word timestamps *and* `"um"`/`"uh"` preservation, `Slot A` and `Slot B` merge into a single pass (`Slot A+B`).

```mermaid
flowchart LR
    subgraph inputs["Inputs"]
        I_VID["Video / Audio"]
        I_PDF["Opt 1 Slide PDF"]
        I_GOAL["Opt Goal / Pasted or Attached Rubric"]
    end

    S0["Slot 0: Media Demuxer & Normalizer (Local Deterministic)"]

    subgraph local_slots["Core Local Slots (local processing; Slot D's MediaPipe sends usage statistics)"]
        SAB["Slot A+B: Verbatim Timestamped ASR (S1, S2, S3; Hard-Block Stock Whisper)"]
        SC["Slot C: Acoustic & Prosody DSP (S4 Pitch, S5 Loudness)"]
        SD["Slot D: Body Landmarker + Framing Gate (B1 Core; Face Deferred)"]
        SE1["Slot E1 (Track A): Static PDF Layout, Density & Contrast (D1a-D1c)"]
    end

    subgraph plugin_slots["Optional Plug-In & Selective-Egress Slots"]
        SB_EXT["Slot B Alt (API Opt): Commercial Filler-Flag ASR (Audio Egress + Consent)"]
        SE2["Slot E2 (Track B): Auto Audio-to-PDF DTW Sync (D2; Exp Screen OCR)"]
        SF["Slot F (Deferred Exp): Gesture Classifier on 10s Clips (B2 Coarse Band)"]
        SG["Slot G (Text LLM — §4.5): HITL Checklist + Claims + Ungraded Notes + Shadow"]
        HITL["HITL Gate: User Edits & Approves Atomic Binary Criteria First"]
    end

    subgraph signals["Canonical §4.3 Signals"]
        SIG_SP["S1-S4 Core (+ S5 Opt)"]
        SIG_BD["B1 Core (+ Opt B2-B3)"]
        SIG_DK["Track A (D1a-D1c) + Track B (D2)"]
        SIG_AI["Binary Checklist + Claim Overlay + Notes + Hidden Shadow"]
    end

    I_VID --> S0
    I_PDF --> SE1
    I_GOAL --> SG

    S0 -->|"Audio"| SAB
    S0 -.->|"Audio (API Opt)"| SB_EXT
    S0 -->|"Audio"| SC
    S0 -->|"High-FPS Frames"| SD
    S0 -.->|"Sampled Frames (Opt)"| SE2

    SAB --> SIG_SP
    SB_EXT -.-> SIG_SP
    SC --> SIG_SP

    SD --> SIG_BD
    SD -.->|"10s Clips"| SF
    SAB -.->|"10s Excerpt"| SF
    SF -.-> SIG_BD

    SE1 --> SIG_DK
    SE1 -.->|"Slide Text"| SE2
    SAB -.->|"Transcript"| SE2
    SE2 -.-> SIG_DK

    SG --> HITL
    HITL --> SG
    SAB -.-> SG
    SIG_SP -.-> SG
    SIG_BD -.-> SG
    SIG_DK -.-> SG
    SG -.-> SIG_AI
```

### Slot Contract Table

| Slot | Job | Boundary | Swappable Examples | Key Rule / Caveat |
| :--- | :--- | :--- | :--- | :--- |
| **Slot 0** | Demux audio/video, normalize audio, extract high-FPS frames | Local deterministic | `ffmpeg`, GStreamer, PyAV | Keeps high-FPS frames intact for `Slot D` hand tracking. |
| **Slot A+B** | Unified verbatim timestamped ASR (or split standard + verbatim) → `S1`, `S2`, `S3` | Local model (required for Metrics-Only) **or** External API (`Slot B Alt`) | **MVP pick (#17):** split — `faster-whisper` `large-v3-turbo` (MIT) for word timestamps (`S1`, `S2`) + CrisperWhisper v1 (`CC-BY-NC-4.0`) verbatim for `S3` · **Alternatives:** CrisperWhisper 2.0, WhisperD, WhisperX/Parakeet · **API (`Slot B Alt`):** ElevenLabs Scribe, MAI-Transcribe, AssemblyAI | **Hard Block (`M3`):** Never use stock or prompted Whisper for `S3` fillers (retains only 2–10%; prompting hallucinates; [references.md](../research/references.md)). CrisperWhisper v1 is non-commercial only: weights are downloaded on first run, never bundled in the installer; revisit before any commercial use. CrisperWhisper 2.0 has no public license yet. Filipino English unverified ([blockers.md](../specs/blockers.md)). |
| **Slot C** | Acoustic & prosody DSP → speaker-normalized F₀ semitones (`S4`) & RMS/clipping (`S5`) | Local deterministic | Praat/`parselmouth` + `librosa`, openSMILE, pyworld | Fast, reproducible, zero external egress. `S4` supported by TED prosody data ([Tanveer et al., 2019](../research/references.md)). |
| **Slot D** | Upper-body & wrist Framing Gate → Pose & Hands motion (`B1`); Face deferred (`B3`/`B4`) | Local CV | MediaPipe Pose/Hand, RTMPose/MMPose, DWPose | Pose & Hands only in MVP. Auto-skips `B1` on cropped PiP/screen-only clips (no fake `"0 gestures"`) and logs exclusion; test cutouts/podiums/occlusion ([test-videos.md](../specs/test-videos.md)). **Hard ban:** zero face ID, demographics, or emotion inference. |
| **Slot E1** | **Track A (Static PDF, zero sync):** `D1a` density, `D1c` contrast/readability, opt `D1b` Assertion-Evidence | Local PDF/layout + opt VLM | `PyMuPDF` + WCAG/layout heuristics + swappable VLM | Single PDF feeds both Track A & optional Track B; no PDF → skip cleanly with gentle hint. Assertion-Evidence (`D1b`) is `E1` for learning/recall, not sales pitches ([Garner & Alley, 2013](../research/references.md)); VLMs still struggle on cross-slide coherence ([VLM-SlideEval, 2025](../research/references.md)) → keep `D1b` Experimental. |
| **Slot E2** | **Track B (Dynamic Usage, same PDF):** Auto audio-to-PDF DTW sync (`D2` overlap) + opt reveal + Tier 2 screen-share OCR | Local (Deck talks) | DTW text/embedding aligner + opt pHash/`CLIP`/`SigLIP` + frame-diff reveal ([Ito & Ichikawa](../research/references.md)) + local OCR | Zero manual timestamps; graded separately from Track A. Tier 2 screen-share OCR stays `M2` Experimental and disabled on live whiteboards/coding demos. `D4` drift is an internal sync helper only — never a speaker grade. |
| **Slot F** | **Deferred Exp:** Classify 10s flagged movement clips (`B2` `illustrator` vs `other`) | Local video model **or** Hosted Multimodal LLM | Multimodal LLM ([Cascio Rizzo et al., 2025](../research/references.md)) or local video model ([Hegde et al., 2026](../research/references.md)) | Pose-only fails. Illustrators are only 6.5% of movements → coarse band only after precision audit & pointing-rule check ([blockers.md](../specs/blockers.md)). |
| **Slot G** | **Optional Text LLM (§4.5 Contract):** HITL binary checklist, claim timestamps, ungraded `L1`/`L2` prose, hidden shadow 0–4 | Hosted text tier **or** Self-hosted open weights (bypassed in Metrics-Only). Keyed providers: Google Gemini (default and recommended), OpenAI, Anthropic, OpenRouter. The user picks the provider in Settings; each provider's default model lives in `app/config/thresholds.yaml` (`llm.providers`). Only the picked provider's key is used, with no silent fallback to another provider or a local CLI: no key shows an `llm_no_key` line and a provider error shows `analyzer_failed_G` in "What We Did Not Assess", each naming the provider. | Gemini, OpenAI, Anthropic, OpenRouter, Prometheus 2 / open weights | User edits & approves atomic binary criteria before evaluation ([Prometheus 2 / AutoRubric / PresentBench](../research/references.md)), avoiding zero-shot Likert verbosity, leniency, and position bias. Never emits numeric grades; pins model, prompt, and params per run. |
