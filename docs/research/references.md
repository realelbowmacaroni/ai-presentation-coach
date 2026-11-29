# Research References & Empirical Evidence Ledger

> **Navigation:** [Project README](../../README.md) · [System Flow](../architecture/system-flow.md) · [Grading & Data](../architecture/grading-and-data.md) · [Blockers](../specs/blockers.md) · [Test Videos](../specs/test-videos.md)

This ledger is the single scholarly source of truth for every peer-reviewed study, evaluation rubric, empirical statistic, license caveat, and validation dataset governing **AI Presentation Coach**. Keeping citations consolidated here preserves strict academic attribution without cluttering the architecture diagrams.

### Evidence Tiers & Attribution Policy

Every metric in the system carries two independent axes ([grading-and-data.md](../architecture/grading-and-data.md)):

- **Axis 1 — Research Evidence Tier (`E1`–`E4`):**
  - **`E1` (Controlled study):** Experimental or causal study directly supporting the construct or design intervention.
  - **`E2` (Large-scale correlation / empirical benchmark):** Replicated observational correlation or large-corpus benchmark.
  - **`E3` (Adjacent theory):** Established learning or argumentation theory applied with explicit domain caveats (e.g., learning vs. persuasion).
  - **`E4` (Heuristic / contested):** Textbook norms, descriptive counts, or contested targets — **never** labeled `"good"`, `"bad"`, or `"poor"`, and **never** assigned numeric targets.
- **Axis 2 — Local Measurement Status (`M1`–`M3`):** Every detector starts at **`M2` (Unvalidated)** until local human-grounded validation (`V1`) passes and is recorded alongside `pipeline_version` (§3.6 Rule 4). Known unreliable detectors are hard-blocked at **`M3`**.
- **Transparent Attribution:** All statistics are attributed to their original studies. Where a primary paper was paywalled and cited via a secondary peer-reviewed review (e.g., Schreiber et al., 2012 via the ETS review) or a web appendix remains unverified (e.g., Cascio Rizzo et al., 2025 Web Appendix A), that limitation is stated explicitly.

---

## 1. Human Reliability & Speech Rubrics

| Source | Sample / Design | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- |
| **Joe et al. (2015)** — ETS Research Report RR-15-36 | 17 speakers, 4 tasks, 5 raters (2 expert, 3 non-expert) | Table 5 ICCs: Vocal Delivery `.75` (unweighted κ `.21`), Visual Aids `.65`, Nonverbal `.64`, Holistic `.63`, Audience Adaptation `.51`, Organization `.50`, Conclusion `.50`, Introduction `.47`, Word Choice `.41`, Persuasion `.23` (unweighted κ `.12`); Supporting Material unscored in Table 5. Non-experts scored Visual Aids and Audience Adaptation significantly higher than experts. | Grounds **"Profile, Never a Composite Grade"** (`overall_score: null`, holistic ICC only `.63`), prohibits scoring `L2` Persuasion/Word Choice, anchors hidden `L1` shadow ratings on Organization (`.50`), and mandates reporting both `ICC(2,k)` and quadratic-weighted κ with expert vs. non-expert raters separated. |
| **Morreale et al.** — NCA Competent Speaker Speech Evaluation Form | Free on ERIC; 8 items; 12 expert raters / 12 speeches | `.92` pooled reliability across 12 expert raters / 12 speeches. | **Active MVP Fallback** (paired with TIP nonverbal items; `TODO-01`). Unblocks MVP without external copyright negotiations — confirm NCA adaptation/redistribution terms. |
| **Tübingen Instrument for Presentation Skills (TIP)** | 22 items (nonverbal items 10–15) | 14–15 items with ICC `> .60`; automated nonverbal model correlation `r = .61`. | **Active MVP Nonverbal Fallback** paired with NCA Competent Speaker (`TODO-01`). |
| **Wörtwein et al. (2015)** | Multimodal vs. unimodal automated presentation modeling | Multimodal model-vs-expert correlation `r = .745`; multimodal outperformed unimodal models *(an earlier secondary claim of `.62 vs .65` was not found in the paper)*. | Combined with TIP (`r = .61`) and ETS holistic reliability (`.63`), establishes **`r ≈ 0.6`** as a realistic automated delivery ceiling. |
| **Schreiber, Paul & Shibley (2012)** — Public Speaking Competence Rubric (PSCR) | 11 items (0–4 scale); 45 speeches | Original ICCs `.54–.93` (informative) and `.37–.88` (persuasive) — *secondary citation via ETS review; 2012 full text paywalled*. | **Deferred to Future / Thesis / Capstone.** Copyright **© Lisa Schreiber** (*"for use only with written permission"*). |
| **Blevins et al. (2025)** — PSCR+ | PSCR + 10 nonverbal items; 4 raters / 4 speeches (Dryad data) | Extends PSCR with dedicated nonverbal dimensions. | **Deferred to Future / Thesis / Capstone** (inherits PSCR permission requirement). |

> [!NOTE]
> **Licence check for the NCA + TIP baseline (dated 2026-11-29; `TODO-01`).** Public sources only.
>
> - **NCA Competent Speaker Speech Evaluation Form** — S. Morreale, M. Moore, D. Surges-Tatum, L. Webster (eds.), *"The Competent Speaker" Speech Evaluation Form and Manual*, 2nd ed., National Communication Association, 2007 ([copy hosted by the University of New England](https://une.edu/pdfs/public-speaking)). The copyright holder is NCA (all rights reserved). Brief excerpts may be quoted with citation, and limited classroom copies are allowed under stated conditions (no fee, full citation, NCA copyright line on every copy). That grant does not cover extensive material, electronic storage or retrieval systems, or any use outside scholarly or educational purposes; those need prior written permission (usually for a fee) from NCA's Publications Manager. The manual also says a purchaser may reprint the form for their own evaluations. An ERIC record and an NCA reuse page were **not confirmed from public sources**.
>   **Status: adaptation and verbatim redistribution unclear; bundling the form text in the app is not allowed without permission.** Safest default: paraphrase item intent in our own words, cite the source, never ship or redistribute the form or its criteria verbatim. Owner action: request written permission from NCA if verbatim use is wanted.
> - **Tübingen Instrument for Presentation Competence (TIP)** — Ruth et al., *Towards a psychometrically sound assessment of students' presentation competence: The development of the Tübingen Instrument for Presentation Competence (TIP)*, cited as "in press, 2020" in Sümer et al. (2021), *Estimating Presentation Competence using Multimodal Nonverbal Behavioral Cues*, [arXiv:2105.02636](https://arxiv.org/abs/2105.02636) (arXiv's non-exclusive distribution licence covers the preprint only). The preprint lists items 10–15 (posture, gestures, eye contact, facial expression, vocal melody/tempo/volume, articulation/fluency/pauses) but gives no reuse terms for the instrument; the primary publication and its licence were **not confirmed from public sources**.
>   **Status: adaptation and redistribution unclear.** Safest default: cite Ruth et al. and Sümer et al., describe the nonverbal facets in our own words, and do not copy TIP item wording or scale text into the repo or app. Owner action: confirm the licence of the primary TIP paper, or ask its authors for permission.
> - Both baselines stay `M2` and any related LLM prose is AI-written, unvalidated. Nothing here claims the tool improves speaking.

> [!NOTE]
> **Local Context Caveat (Philippine *Purposive Communication*):** No peer-reviewed, validated rubric specifically designed for Philippine *Purposive Communication* courses was identified during the literature audit. When upgrading from MVP to formal Thesis/Capstone validation (`V2`), run a local inter-rater reliability check (minimum 1 course instructor + 3 anchor clips, reporting expert and non-expert `ICC(2,k)` and quadratic-weighted κ separately).

---

## 2. Speech, Fillers & Prosody

| Source | Scope / Corpus | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- |
| **Stock Whisper Filler Studies** (3 full-text peer-reviewed studies) | Evaluation of stock and prompted Whisper on filled pauses (`"um"`, `"uh"`) | Stock Whisper strips **90–98%** of filled pauses (retains only **2–10%**). Prompting Whisper raises recall only to **~41%** while introducing hallucinated fillers. | Justifies permanent **`M3` Hard Block** on stock or prompted Whisper for `S3` filler detection; stripped by the UI Projection Firewall. |
| **Nyra Vendor Benchmark & Verbatim ASR Candidates** | Verbatim filler-preserving ASR models and APIs (`CrisperWhisper`, `WhisperD`, fine-tuned L2 verbatim Whisper; APIs such as ElevenLabs Scribe, MAI-Transcribe, AssemblyAI) | Vendor benchmark reports ~91–96% F1 for specialized verbatim engines, but some commercial filler-flag APIs hallucinate fillers; Google/AWS/Azure filler preservation is unverified. | **License & Accent Caveats (`TODO-05`, `TODO-17`):** **CrisperWhisper v1 is `CC-BY-NC`** (non-commercial) and **CrisperWhisper v2.0 commercial/classroom license requires verification**. Filipino English accuracy is unverified; Metrics-Only zero-egress mode requires a local verbatim model; full validation must report both **precision and recall** (never F1 alone or circular ASR-vs-ASR checks). |
| **Miller et al. (1976)** | Speaking rate (`S1`) and listener perception | Documents speaking pace norms; target bands remain contested across contexts. | Cite `120–180 WPM` strictly as an **`E4` textbook norm** — never a numeric target (`"aim for N WPM"` prohibited) and never labeled `"good"`/`"bad"`/`"poor"`. `S2` pauses and `S5` loudness are likewise descriptive `E4` counts/flags only. |
| **Tanveer et al. (2019)** | 2,231 TED talks (~5.5M viewer ratings), transcripts & prosody | Prosody + transcript features predict audience ratings (AUC `.83` vs. `.78`). | Grounds `S4` speaker-normalized pitch variation (`F₀` in semitones) at **`E2`**. Display raw speaker-normalized semitones first. |
| **Chattoraj et al. (2020)** | Fairness audit of TED talk audience ratings | Documented race and gender bias in TED speaker ratings. | Demotes TED reference percentiles to **Low Priority / Deferred** (`TODO-06`, `TODO-14`). Verify TED Terms of Use before any reference distribution use; **never** frame TED speakers as `"good speakers"` or build cross-user leaderboards. |

---

## 3. Gestures & Visual Delivery

| Source | Scope / Design | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- |
| **Cascio Rizzo et al. (2025)** | TED gesture analysis, MediaPipe hand-motion energy, and multimodal LLM classification | MediaPipe hand-motion energy correlates **`r = .74`** with human perception. *Illustrative* gestures are an **`E1`** construct but comprise only **6.5%** of hand movements (pose-only classifiers fail badly). Multimodal LLM precedent (Gemini 1.5 Pro on 10s clips + transcript) achieved **`.80` accuracy / `.81` F1** (human κ `.74`), though **Web Appendix A precision/recall remains unverified**. | Upgrades `B1` Gesture Activity Timeline to **`E2`** (energy, no target; auto-skipped via `Slot D` Auto Framing Gate when wrists are cropped/hidden so fake `"0 gestures"` are never emitted). Defers `B2` illustrative-gesture share to optional on-demand **`Slot F`** coarse band pending an in-house precision audit and pointing-gesture rule (`TODO-13`). |
| **Hegde et al. (2026)** | Local trained video gesture classifier (two-way split) | Reached **`75.8%`** accuracy locally without external multimodal API calls. | Viable **local zero-egress alternative** to hosted MLLMs for optional `Slot F` (`B2`). |

> [!NOTE]
> **Deferred / Non-Graded Visual Signals & Hard Ethics Bans (§4.6):** `B3` Facing-the-audience (`E2`/`E4`) measures head orientation only (explicitly **not** true gaze tracking; deferred from MVP along with the Face landmarker). `B4` Posture/swaying (`E4`) rests on ad hoc rules from prior tools and remains hidden/deferred. Face recognition, identity tracking, demographic inference, and emotion inference are strictly banned.

---

## 4. Slide Design (Track A) & Slide Usage (Track B)

Static slide design (**Track A**, PDF alone, zero video sync) and dynamic slide delivery (**Track B**, video/audio + same PDF) are evaluated separately so cluttered slides are never conflated with speaking delivery.

| Source | Track | Sample / Scope | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- | :--- |
| **Garner & Alley (2013)** | Track A (Static) | Controlled study (`N ≈ 110–111` engineering students) | **Assertion-Evidence** slides (concise full-sentence takeaway headline + visual evidence) outperformed bullet walls on comprehension, cognitive load, and 1-week recall. | **`E1`** for learning/technical talks (`D1a` clutter / `D1b` Assertion-Evidence). **Mandatory caveat:** evidence reflects learning outcomes, not persuasive or sales pitches. |
| **Mayer — Cognitive Theory of Multimedia Learning (CTML)** | Track A & Track B | Multimedia learning theory (Coherence, Signaling, Redundancy, Spatial Contiguity) | Extraneous text, poor visual signaling, and verbatim spoken-text redundancy increase cognitive load during instruction. | **`E3`** (carries learning-vs-persuasion caveat). Grounds Track A deterministic checks (`D1a` density, `D1c` WCAG contrast/readability) and Track B (`D2` slide-reading overlap). |
| **LecEval (2025), SLATE (2025/2026), PresentBench (2026)** | Track A (Static) | Automated slide evaluation frameworks; PresentBench covers 238 instances (avg 54.1 atomic binary checks) | Decomposed **atomic binary checklists** consistently outperform holistic 1–5 Likert ratings for automated slide assessment. | Guides `Slot E1` rubric design (`D1a–D1c`) and supports binary evaluation over numeric Likert scales. |
| **VLM-SlideEval (Microsoft, 2025)** | Track A (Static) | Benchmark of Vision-Language Models on slide decks | VLMs perform well on per-slide layout and element extraction but still struggle on **cross-slide narrative coherence**. | Keeps `D1b` (Assertion-Evidence / visual-to-text VLM check) strictly **`Experimental`** until locally validated. |
| **Ito & Ichikawa (*JCAL*)** | Track B (Dynamic) | Cumulative/progressive visual reveal synced with narration | Gradual element reveal synchronized with spoken narration guided viewer gaze and improved comprehension. | **`E2` (emerging)** → optional future Track B `REV` (frame-diff progressive reveal check). |
| **Literature Audit — `D3` Dwell Time & `D4` Slide Drift** | Non-Graded | Review of slide timing and audio-to-slide alignment literature | Confirmed **zero empirical studies** linking uniform seconds-per-slide (`D3`) to presentation quality (heuristics like `10/20/30` and `12–60s` conflict 2x–10x; title slides take `<30s` vs. data slides `3–5 min`). `D4` DTW drift is studied strictly as technical audio-to-slide alignment, never a speaker grade (good speakers skip slides or handle Q&A). | Remove all fixed `D3` bands (`TODO-20`); render `D3` strictly as a descriptive timeline relative to the speaker's own median. Keep `D4` strictly as an internal sync helper, never a grade. |

---

## 5. LLM Checklists, Argument Structure & Synergy

| Source | Scope / Benchmark | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- |
| **Prometheus 2 / AutoRubric / PresentBench (2026)** | Automated LLM rubric evaluation vs. human raters | **Human-in-the-loop (HITL) user-approved atomic binary checklists** outperform zero-shot LLM Likert grading. Zero-shot Likert scoring suffers **verbosity bias** (penalizing raw ASR disfluencies), **leniency**, **self-preference**, **position bias**, and **prompt fragility** (~1 rubric point deviation). | Grounds optional Tier 2 HITL Binary Checklist (`G-CHK`, `E2` paradigm; zero numeric score) and confines `L1` 0–4 ratings strictly to hidden `shadow_ratings[]` for offline `V3` research. |
| **Wachsmuth et al. (2017)** | Computational argumentation quality taxonomy | Separates observable **claim–evidence cogency structure** from subjective rhetorical persuasiveness. | Grounds **`E3`** timestamped *"Observed / Not clearly observed"* HITL evidence outputs tagged `"AI-assisted, unvalidated"` (zero numeric score). |
| **MARQ / DBATES (Hasan et al., EMNLP 2021)** | Multimodal argument–delivery synergy in binary competitive debates | Achieved **`81.91%` accuracy** (**`22.7%` error reduction**) on *binary competitive debates*, but does not generalize to open-ended classroom coaching or custom rubrics. | Demotes **Automated Argument–Delivery Synergy Score (`SYN`)** to **Low Priority / Phase 2 Research**. Replaced in Tier 2 by a non-graded visual **Claim–Delivery Co-Occurrence Timeline** overlaying claims on pitch/pause/gesture timelines for speaker inspection. |

---

## 6. Post-Upload vs. Live Coaching

Peer-reviewed HCI and VR/AR studies reveal a consistent **awareness vs. cognitive-load trade-off** rather than an absence of live-coaching research:

| Source | Sample / Design | Key Empirical Findings | Project Decision & Caveats |
| :--- | :--- | :--- | :--- |
| **Rhema** (Tanveer et al., 2015) & **Logue** (Damian et al., 2015) | Real-time wearable / HUD speaking feedback | Ultra-sparse, threshold-based live cues can assist isolated habits, whereas dense real-time dashboards split speaker attention and raise cognitive load. | Restricts any future live cue mode to **1 minimal threshold cue + cooldown** — never a multi-metric live dashboard. |
| **Presentation Trainer** (Schneider et al., 2016) | Quasi-experimental (`N = 40`), tool-logged outcomes | ~20% filler detection accuracy and **no measurable filler reduction**; illustrates how circular tool-only evaluation masks detector failure. | Prohibits circular tool-only validation (`V1` must be human-grounded) and forbids claiming filler reduction. |
| **Ochoa & Dominguez (2020)** | Randomized controlled trial (226 randomized / 180 completers) | Small overall grade gain (**`d = 0.25`**, `<4%` of max grade); filled pauses barely changed. | Directly enforces §3.7 guardrail: **never claim the tool improves speaking or reduces fillers.** |
| **Chollet et al. (2021)** | 63 recruited / 6 dropped; 4 crowd raters | Live feedback boosted motivation, but **after-action delayed feedback outperformed live feedback** for personalized training outcomes. | Establishes **Post-Upload review as Core (`E2`)**. |
| **2023–2025 VR/AR Live-vs-Delayed Studies** (e.g., *Ovation* / Univ. of Twente) | Comparative studies of real-time vs. delayed coaching in VR/AR | Live cues boosted micro-habit awareness but **broke psychological flow** and lost to after-action delayed feedback for stable skill retention. | Positions live coaching strictly as an optional/future **Solo-Practice Scaffolding** add-on (`E2/Mixed` solo rehearsal only; **`E4/Contraindicated`** in front of a live audience). |

---

## 7. Validation Datasets & Benchmarks

| Dataset / Benchmark | Contents & Scale | Access / Licensing & Project Role |
| :--- | :--- | :--- |
| **SOPHIAS (Becerra et al., 2026)** | 50 classroom talks with slides, clicker/presenter logs, and teacher + peer rubrics | **Controlled DUA required.** Benchmark for classroom Track A/B slide alignment (`V1`) and rubric agreement (`V2`). |
| **Tanveer TED Dataset (2019)** | 2,231 TED talks, transcripts, and prosody features | **Public research release.** Verify TED Terms of Use (`TODO-14`) and audit demographic bias (Chattoraj et al., 2020; `TODO-06`) before any reference distribution use. |
| **Chollet Corpus (2016) & OpenOPAF (2024, *JLA* 11(3))** | Audio-visual expert ratings & open-source presentation feedback baseline | **Research benchmark** for multimodal delivery correlation (`V2`) and open-source baseline comparisons. |
| **PresentBench (2026) & VLM-SlideEval (2025)** | Static slide evaluation benchmarks (PresentBench: 238 instances, avg 54.1 binary checks; VLM-SlideEval: per-slide vs. cross-slide VLM evaluation) | **Slide evaluation benchmarks** guiding Track A (`D1a–D1c`) binary checklist design and `D1b` cross-slide caveats. |

> [!TIP]
> **Engineering Smoke Tests vs. Validation Datasets:** Public YouTube talks used for engineering pipeline smoke tests (framing gate, whiteboard override, MIT 6.S191 companion PDF sync) are tracked separately in [test-videos.md](../specs/test-videos.md) and are **never** substituted for unedited human validation corpora.
