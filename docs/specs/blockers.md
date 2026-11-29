# MVP Blockers vs. Deferred Thesis / Capstone Scope

> **Navigation:** [Project README](../../README.md) · [System Flow](../architecture/system-flow.md) · [Grading & Data](../architecture/grading-and-data.md) · [Research References](../research/references.md) · [Test Videos](./test-videos.md)

This tracker separates the **4 lightweight items that actually block starting `app/`** from the **formal human-rater studies and P1–P2 backlog explicitly deferred to Thesis / Capstone**.

> [!IMPORTANT]
> **Honest MVP Posture (§3.2 & §3.6):** Launching MVP does **not** require a formal multi-rater study. Every detector starts honestly tagged **`M2` (Unvalidated)**, `overall_score` stays `null`, hidden `shadow_ratings[]` stay off/unrendered, and known-broken detectors (stock or prompted Whisper for `S3` fillers) remain hard-blocked as **`M3`**.

---

## Part 1 — What Actually Blocks Starting `app/` (MVP Fast Track)

Only **4 short items** stand between docs sign-off and building the core MVP:

| # | Item | Scope | Action Needed to Unblock `app/` |
| :---: | :--- | :--- | :--- |
| **1** | **Architecture & Layout Sign-Off (Owner)** | Docs & workflow | Owner gives final OK on the restructured `docs/` architecture and planned collaboration/lock workflow for `app/`. |
| **2** | **`TODO-05` (MVP Scope) — Verbatim ASR Pick + Quick DIY Check** | `Slot A+B` (`S3` fillers) | Pick a legally usable verbatim ASR engine — verify **CrisperWhisper 2.0** commercial terms (**v1 is `CC-BY-NC`**) OR choose an alternative local verbatim model (e.g., `WhisperD`, fine-tuned verbatim Whisper) or consented commercial filler-flag API (**NEVER** stock or prompted Whisper `M3`; Metrics-Only mode needs a local model). Run a **quick DIY real-speaker count check** on 2–3 short unedited clips (including Filipino English) to confirm `S3` neither drops nor hallucinates fillers. *(Keeps `S3` honestly tagged `M2 / Experimental`.)* |
| **3** | **`TODO-02` — Consent & Retention Copy** | Intake gate (§4.6) | Draft short plain-English consent screen text disclosing: (a) optional 3rd-party LLM/ASR egress, (b) 1-click **Metrics-Only (Zero 3rd-Party Egress)** toggle, (c) default raw-video/audio auto-delete after local feature extraction, and (d) §4.6 bans (no face recognition, demographic/emotion inference, LIWC, or leaderboards). |
| **4** | **`TODO-01` (MVP Decided) — Quick License Check Only** | Base rubric | Owner decided MVP uses the free **NCA Competent Speaker (8 items, ERIC) + TIP (nonverbal items 10–15)** reference ([references.md](../research/references.md)). Confirm NCA adaptation/redistribution terms only. *(No professional grading required to launch MVP.)* |

### MVP Pre-Code Checklist

- [ ] **Owner sign-off** on `docs/` architecture & `app/` layout.
- [ ] **`TODO-05` (MVP):** Legally usable verbatim ASR selected + quick 2–3 clip DIY unedited count check passed (stock/prompted Whisper `M3` hard block enforced).
- [ ] **`TODO-02`:** Short plain-English consent, Metrics-Only toggle, and raw-media auto-delete copy finalized.
- [ ] **`TODO-01` (MVP):** NCA Competent Speaker adaptation terms confirmed for the active **NCA + TIP** baseline.

---

## Part 2 — Explicitly Deferred to Future / Thesis / Capstone (NOT Blocking MVP)

These research, governance, and secondary engineering items are tracked for formal classroom validation and later iterations — **none of them block MVP development**:

| Area / IDs | What It Covers | Why It Does Not Block MVP |
| :--- | :--- | :--- |
| **Professional Rater Study & Instructor Session** (`V1–V5`, `TODO-03`, `TODO-04`, `TODO-08`, `TODO-09`) | 30 talks × 3 raters reporting both `ICC(2,k)` and quadratic-weighted κ (expert vs. non-expert separated), `M2 → M1` precision gate (±10% on 8/10 clips stored with `pipeline_version`), `M2` preview vs. strict Experimental display policy, hidden `L1` shadow & HITL checklist comparison vs. humans (checking verbosity/leniency bias), `V4` student comprehension, and Philippine *Purposive Communication* local rubric check. | Until run, MVP ships honestly with all detectors badged **`M2`**, zero composite grade (`overall_score: null`), and hidden shadow ratings unrendered. |
| **Full Verbatim Filler Benchmark & Accent Audit** (`TODO-05` Full, `TODO-17`) | Hand-label **150–400 fillers** across **20–30 speakers** (including Filipino English and noisy classroom audio) and measure both **precision and recall** + `V5` accent/bias fairness audit. | MVP uses the quick 2–3 clip DIY check and keeps `S3` labeled `M2 / Experimental` until full `V1` passes. |
| **PSCR / PSCR+ Written Permission** (`TODO-01` Future) | Contact **© Lisa Schreiber** for written permission to adopt PSCR (Schreiber et al., 2012) / PSCR+ (Blevins et al., 2025). | Only needed if upgrading from the free **NCA + TIP** baseline for a formal thesis or capstone. |
| **TED Reference Percentiles & Bias Audit** (`TODO-06`, `TODO-14`) | Audit TED demographic bias (Chattoraj et al., 2020) and verify TED Terms of Use before building any `S4` reference percentiles. | MVP displays raw speaker-normalized semitones (`S4`); TED percentiles are Low Priority / Deferred. |
| **Externalized Threshold & Preset Tuning** (`TODO-07`) | Refine `app/config/thresholds.yaml` hypotheses and setting caveat presets (`Class`, `Pitch`, `Lab-Research`, `Other`) tracked by `config_hash`. | MVP ships with documented initial YAML hypotheses; offline re-scoring against §4.3 features requires zero re-recording. |
| **Framing, Occlusion & Chroma Stress Testing** (`TODO-12`) | Validate `Slot D` (`B1` Auto Framing Gate) across podiums, seated occlusion, low-res webcams, side angles, PiP corners, screen-only clips, and greenscreen cutouts using [test-videos.md](./test-videos.md). | Smoke-tested during MVP build; formal `M2 → M1` sign-off belongs to `V1`. |
| **On-Demand `B2` Gesture Classifier** (`TODO-13`) | In-house precision audit for `Slot F` (`B2` illustrative gestures — 6.5% base rate; decide pointing rule; MLLM vs. local video model). | Deferred Tier 2 experimental add-on (MVP uses `B1` hand-motion energy only). |
| **Track B Auto DTW & Tier 2 Screen-Share OCR** (`TODO-16`) | Validate automatic audio-to-PDF DTW alignment (`D2`; `D4` sync helper only) when classroom slides are barely visible, plus Tier 2 clean screen-share OCR (`M2` Experimental, disabled on live whiteboards/code demos). | Track A static PDF (`D1a`, `D1c`) works without sync in MVP; slides-in-video without PDF show a non-blocking *"Drop PDF"* hint. |
| **Non-PDF Decks & Intake Guardrails** (`TODO-18`) | Safe PPTX/Keynote → PDF conversion and clip duration / file size / slide count caps. | MVP accepts standard PDF decks directly. |
| **Zero Fixed `D3` Dwell-Time Bands** (`TODO-20`) | Ensure all fixed seconds-per-slide bands (`10/20/30`, `12–60s`) remain absent; render `D3` strictly as a descriptive timeline relative to the speaker's own median (never graded). | Enforced by spec from day one ([references.md](../research/references.md)). |
