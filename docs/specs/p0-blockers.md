# Open P0 Blockers, Instructor Governance Gates & Research Backlog

> **Navigation:** [Project README](../../README.md) · [Specs Index](./README.md) · [Architecture Diagrams](../architecture/diagrams.md) · [Interactive Explorer](../architecture/interactive-explorer.html) · [App Placeholder](../../app/README.md) · [Repo Status](../status.md)

This tracker records every **P0 release blocker**, **instructor governance gate**, and **P1–P2 validation/engineering TODO** required before deploying **AI Presentation Coach** in a live classroom or promoting any detector from `M2` (Unvalidated) to `M1` (Validated).

> [!IMPORTANT]
> **Hard Research-First Policy (§3.2 & §3.6):** Every v1.0 detector starts at **`M2`**. Known unreliable detectors (such as stock or prompted Whisper for `S3` filler words) are hard-blocked as **`M3`** and must never reach the UI. No detector may be promoted to **`M1`** without human-grounded validation (`V1`) stored alongside `pipeline_version` (§3.6 Rule 4).

---

## 1. Open P0 Blockers (Must Clear Before Classroom Pilot)

| ID | Blocker | Category | Status | Blocking Scope |
| :--- | :--- | :--- | :--- | :--- |
| **`TODO-05`** | Verbatim timestamped ASR selection, license verification & local filler benchmark | Engineering / Legal / Validation | **OPEN (BLOCKING)** | `Slot A+B` (`S3` filler-word rate & unified ASR pass) |
| **`TODO-01`** | Rubric skeleton legal clearance & local Purposive Communication reliability check | Legal / Research | **OPEN (BLOCKING)** | Base rubric alignment (`PSCR`/`PSCR+` vs `NCA` + `TIP`) |
| **`TODO-02`** | Consent, retention & external-egress disclosure copy | Privacy / Ethics | **OPEN (BLOCKING)** | Intake consent gate, Metrics-Only mode, default raw-media purge |
| **`TODO-03`** | Instructor sign-off on `V1` `M2 -> M1` precision gate & dual agreement metrics | Instructor Governance | **OPEN (GATE)** | Promoting any detector to `M1` (`ICC(2,k)` + quadratic-weighted $\kappa$) |
| **`TODO-04`** | Instructor policy on `M2` preview placement vs strict Experimental routing & weak `E4` pruning | Instructor Governance | **OPEN (GATE)** | Report layout for unvalidated `M2` deterministic counts |

---

### `TODO-05` — Verbatim Timestamped ASR for `S3` Filler Words (`BLOCKING`)

- **Hard Block (`M3`):** **NEVER** use stock Whisper or prompted Whisper for `S3` filler-word detection. Across three peer-reviewed studies, stock Whisper suppresses disfluencies and retains only **2–10%** of fillers; prompting raises recall only to ~41% *while introducing hallucinated fillers*. Any stock/prompted Whisper filler detector is permanently tagged `M3` and stripped by the UI Projection Firewall.
- **Architectural Choice (Unified `Slot A+B` vs Split `Slot A` + `Slot B`):**
  - **Local Candidates (Required for Metrics-Only Zero-Egress Mode):** `CrisperWhisper 2.0`, `WhisperD`, or a fine-tuned L2 verbatim Whisper model (or split `faster-whisper` / `WhisperX` / `Parakeet` for `S1–S2` + dedicated local verbatim model for `S3`).
  - **Commercial License Risk:** Nyra's vendor benchmark reports ~91–96% F1, but **CrisperWhisper v1 is `CC-BY-NC`** and **CrisperWhisper v2.0 commercial/classroom license terms are currently unverified**. License terms must be verified in writing before bundling.
  - **External API Alternatives (`Slot B Alt`):** Commercial filler-flag ASR APIs (e.g., ElevenLabs Scribe, MAI-Transcribe, AssemblyAI). Requires explicit audio-egress consent (`TODO-02`), incurs per-minute cost, cannot run in Metrics-Only mode, and must be audited for filler hallucinations (Google/AWS/Azure filler preservation is also unverified).
- **Required Validation Benchmark (`V1` + `TODO-17`):**
  - Hand-label **150–400 fillers** across **20–30 speakers including Filipino English**.
  - Measure and log **both precision AND recall** (never F1 alone, and never circular ASR-vs-ASR evaluation).
- **Exit Criteria:**
  1. License cleared for chosen local verbatim engine (and/or documented API fallback with consent toggle).
  2. Local `V1` precision and recall meet instructor gate (`TODO-03`) across standard and Filipino English clips.
  3. Validation result recorded alongside `pipeline_version` (§3.6 Rule 4); `S3` stays in **Experimental (`M2`)** (or disabled) until cleared, and UI copy never claims the tool reduces fillers (§3.7).

---

### `TODO-01` — Pluggable Rubric Skeleton & Legal Clearance (`BLOCKING`)

- **Primary Candidate:** **PSCR** (Schreiber et al., 2012; 11 items, 0–4; original ICCs `.54–.93` informative / `.37–.88` persuasive on 45 speeches — *secondary citation via ETS review; 2012 full text paywalled*) + **PSCR+** (Blevins et al., 2025; +10 nonverbal items, 4 raters / 4 speeches).
  - **Legal Action Required:** Obtain **written permission from © Lisa Schreiber** before incorporating PSCR / PSCR+ item text or scoring descriptors into the repository, prompts, or UI.
- **Workable Fallback:**
  - **NCA Competent Speaker Speech Evaluation Form** (ERIC free; 8 items; `.92` pooled reliability across 12 expert raters / 12 speeches — *confirm NCA license/redistribution terms first*).
  - Paired with **Tübingen Instrument for Presentation Competence (TIP)** nonverbal items 10–15 (22 items total, 14–15 with ICC `> .60`; automated nonverbal correlation $r = .61$).
- **Local Course Gap:** No peer-reviewed validated rubric specifically for **Purposive Communication** was found. Before classroom use, run a local inter-rater reliability check (minimum 1 course instructor + 3 anchor clips, reporting expert vs non-expert agreement separately).
- **Exit Criteria:**
  1. Written permission secured for PSCR/PSCR+ *or* NCA license terms confirmed for the NCA + TIP fallback.
  2. Local Purposive Communication reliability check completed with `ICC(2,k)` and quadratic-weighted $\kappa$ logged.
  3. Rubric items mapped cleanly to `E1–E4` and isolated hidden `shadow_ratings[]` while preserving `overall_score: null`.

---

### `TODO-02` — Consent, Retention & Privacy Disclosure Copy (`BLOCKING`)

- **Required Disclosures on Pre-Upload Consent Screen (§4.6):**
  1. **External LLM Egress (Standard Mode):** Explicitly disclose what leaves the server when external Text LLM features (`Slot G` HITL checklist, claim extraction, ungraded `L1`/`L2` notes) are enabled: clean transcript, gated metrics JSON, slide timeline, and user-approved checklist criteria (with selected frames/audio transmitted *only* on explicit user opt-in).
  2. **Optional External ASR Audio Egress:** If a commercial filler-flag ASR API (`Slot B Alt`) is active, explicitly disclose raw audio egress and per-clip processing.
  3. **Metrics-Only (Zero 3rd-Party Egress) Mode:** Clearly present the 1-click privacy toggle that bypasses all external APIs and LLMs and runs strictly local analyzers (requiring a local verbatim ASR model for `S3`).
  4. **Default Raw-Media Auto-Delete:** Clearly state that uploaded/recorded raw video and audio files are **automatically deleted after local feature extraction**, retaining only canonical §4.3 timestamped JSON events and isolated hidden `shadow_ratings[]`.
  5. **Hard Ethics Bans (§4.6):** Explicitly reassure speakers that the system **never** performs face recognition, identity tracking, demographic inference, emotion inference, opaque LIWC scoring, or cross-user leaderboards.
- **Exit Criteria:**
  1. Plain-language consent screen copy reviewed with the course instructor / institutional privacy guidelines.
  2. Consent state, `privacy_mode`, and purge verification logged in session provenance (never storing raw media past extraction by default).

---

### `TODO-03` & `TODO-04` — Instructor Governance Gates (`M2 -> M1` & Preview Routing)

Run the **Part 5 Instructor Session** (5–10 consented class talks scored with the instructor's usual rubric *first*, before viewing any system report or checklist) to settle two governance decisions:

- **`TODO-03` — `V1` Accuracy Gate (`M2 -> M1` Promotion):**
  - **Proposed Default Threshold:** Detector output within **$\pm 10\%$ of human ground truth on at least 8/10 pilot clips** (plus clean precision & recall on `S3` fillers per `TODO-05`).
  - **Mandatory Dual-Statistic Reporting:** Every validation report MUST publish **both `ICC(2,k)` (headline) and quadratic-weighted $\kappa$**. (ETS RR-15-36 Table 5 demonstrated why statistic choice matters: Vocal Delivery ICC was `.75` while unweighted $\kappa$ was only `.21`; Persuasion ICC was `.23` with $\kappa = .12$.) Expert and non-expert raters must be reported separately.
  - **Realistic Human Ceiling:** Anchor expectations around **$r \approx 0.6$** (Wörtwein et al., 2015 model-vs-expert $r = .745$; TIP automated nonverbal $r = .61$; ETS holistic human reliability is only `.63`).
- **`TODO-04` — `M2` Display Policy & Dropping Weak `E4` Metrics:**
  - **Policy Nuance to Resolve:** All v1.0 detectors start at `M2`. Strict **§3.6 Rule 3** routes all `M2` items into **Experimental** until `V1` promotes them to `M1`. However, the Part 5 Prototype and §4.3 example JSON (`"metric": "S1", "measurement_status": "M2", "display": "measured"`) allow mature deterministic low-inference counts (`S1`, `S2`, `S4`, `D1a`, `D1c`) to preview under **Measured** *only* while visibly wearing their `M2` badge until `V1` passes.
  - **Decision Required:** Instructor confirms whether to (a) enforce strict Experimental routing for all `M2` metrics or (b) permit `M2`-badged preview of deterministic counts in Measured, and identifies any noisy/unhelpful `E4` metrics to drop.

---

## 2. Secondary P1–P2 TODOs & Research Backlog

| ID | Priority | Component / Metric | Requirement & Literature Caveat |
| :--- | :--- | :--- | :--- |
| **`TODO-06` / `TODO-14`** | P1 / P2 | `S4` Pitch / TED Reference Percentiles | Deferred from MVP. Audit TED demographic/speaker bias (**Chattoraj et al., 2020** caution) and verify **TED Terms of Use (ToU)** before using the Tanveer (2019; 2,231 talks) corpus as a user-facing reference distribution. Render raw speaker-normalized semitones first. |
| **`TODO-07`** | P1 | `app/config/thresholds.yaml` | Refine externalized threshold hypotheses (Decision D5) and talk-setting caveat presets (`Class`, `Pitch`, `Lab-Research`, `Other`) from the instructor session; track every run by `config_hash` and re-score offline against persisted §4.3 features without re-recording. |
| **`TODO-08`** | P1 | `L1` Hidden Shadow & HITL Checklist (`V3`) | Compare hidden `L1` 0–4 ratings (anchored on ETS Organization `.50`) and user-approved HITL binary checklists against human raters on the same clips. Check for LLM **verbosity bias** (penalizing raw ASR disfluencies), **leniency**, **self-preference**, and **position bias**. Require LLM-vs-human $\ge$ human-vs-human `ICC(2,k)` / quadratic-weighted $\kappa$ + explicit professor sign-off before revealing any shadow dimension. |
| **`TODO-09`** | P1 | Validation Corpora & DUAs (`V1–V5`) | Assemble datasets: Local pilot set (30 talks, 3 raters/clip, min 1 instructor + 3 anchor clips), **SOPHIAS (2026)** (50 classroom talks w/ slides, clicker logs & teacher/peer rubrics — controlled DUA required), **Tanveer TED** (2,231 talks — check ToU), **Chollet Corpus + OpenOPAF**, Local Filler Set (`TODO-05`), and **PresentBench / Local Annotated Decks** for Track A `D1b`. |
| **`TODO-12`** | P1 | `Slot D` Pose & Hands (`B1`) | Stress-test body landmarker under podiums, seated/upper-body occlusion, low-resolution webcams, and side camera angles before promoting `B1` to `M1`. |
| **`TODO-13`** | P2 | `Slot F` Gesture Classifier (`B2`) | Deferred from MVP. **Cascio Rizzo et al. (2025)** showed illustrators represent only **6.5%** of hand movements (low base rate), and Web Appendix A precision/recall remains unverified. Run an in-house precision audit and decide whether pointing counts before enabling coarse-band `B2` (multimodal LLM precedent: Gemini 1.5 Pro `.80` acc / `.81` F1, human $\kappa = .74$; local video model Hegde et al., 2026: `75.8%`). |
| **`TODO-16`** | P1 | `Slot E2` Dynamic Slide Sync (`D2`) | Validate automatic **audio-to-PDF DTW alignment** with zero manual timestamps, specifically testing classrooms where projected slides are barely visible or out of frame. Keep `D4` slide drift strictly as an under-the-hood sync helper, never a speaker grade. |
| **`TODO-17`** | P0 / P1 | Accent & Bias Audit (`V5`) | Validate verbatim ASR (`S1–S3`) and prosody (`S4`) fairness across **Filipino English**, L2 accents, and noisy classroom audio (cross-referenced with `TODO-05` and Chattoraj et al., 2020). |
| **`TODO-18`** | P2 | Intake Guardrails & Non-PDF Decks | Define safe conversion path for non-PDF slide decks (e.g., PPTX/Keynote → PDF) and enforce max clip duration, file size, and slide count limits with clear user messaging. |
| **`TODO-20`** | P1 | `D3` Slide Dwell Time | **Remove all fixed `D3` seconds-per-slide bands** (`10/20/30`, `12–60s`). Confirmed zero supporting studies link uniform dwell time to presentation quality (title slides `<30s` vs dense data slides `3–5 min`). Render `D3` strictly as a descriptive timeline relative to the speaker's own median — never graded. |

---

## 3. Sign-Off Checklist (Pre-Pilot Gate)

- [ ] **`TODO-05`:** Verbatim ASR license verified; `V1` precision & recall passed on 150–400 local fillers (20–30 speakers incl. Filipino English); stock Whisper `M3` hard block verified by unit tests.
- [ ] **`TODO-01`:** Written permission for PSCR/PSCR+ (© Lisa Schreiber) *or* NCA license check + TIP fallback confirmed; local Purposive Communication reliability check logged.
- [ ] **`TODO-02`:** Consent, external egress, Metrics-Only toggle, and raw-media auto-delete disclosures reviewed and live in intake flow.
- [ ] **`TODO-03`:** Instructor signed off on `V1` promotion threshold (proposed $\pm 10\%$ on 8/10 clips) and dual `ICC(2,k)` + quadratic-weighted $\kappa$ reporting.
- [ ] **`TODO-04`:** Instructor confirmed `M2` preview policy (strict §3.6 Rule 3 Experimental vs `M2`-badged Measured preview for deterministic counts) and finalized weak `E4` exclusions.
