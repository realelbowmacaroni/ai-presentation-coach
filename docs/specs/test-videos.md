# Smoke-Test Videos & DIY MVP Check Guide

> **Navigation:** [Project README](../../README.md) · [System Flow](../architecture/system-flow.md) · [Grading & Data](../architecture/grading-and-data.md) · [Research References](../research/references.md) · [Blockers](./blockers.md)

This batch of **9 archetype videos plus 3 extra cases (12 public YouTube links in total)** covers the real-world video setups the pipeline must handle cleanly without crashing or emitting fake metrics.

---

## How MVP Testing Works (Zero Professional Graders Needed)

1. **Real-speaker pipeline smoke tests (these 12 URLs):** Verify `Slot 0` media demuxing, `Slot D` Auto Framing Gate on PiP webcams / screen-only voiceovers / greenscreen cutouts, `Props / Demo / Mixed` whiteboard routing, Track A + Track B sync with the MIT 6.S191 companion PDFs, and zero crashes.
2. **DIY unedited filler count check (2–3 short self/friend clips):** Polished YouTube talks edit out `"um"`/`"uh"` fillers and awkward pauses — record 2–3 unedited 1–2 min clips (including Filipino English) so anyone with ears can confirm the verbatim ASR catches real fillers without hallucinating (`TODO-05` in [blockers.md](./blockers.md)).
3. **Links only — zero `.mp4` commits:** Never download or commit copyrighted video/audio files into Git (excluded by `.gitignore` and §4.6 default raw-media auto-delete).
4. **Never a normative `"good speaker"` benchmark:** Do not build percentiles, numeric targets, or speaker leaderboards from TED or YouTube talks (Chattoraj et al., 2020 bias caution in [references.md](../research/references.md)).

---

## Smoke-Test Batch (9 Archetypes + 3 Extra Cases, Public URLs)

| Archetype | Video Link | Channel | What It Tests |
| :--- | :--- | :--- | :--- |
| **1. Full-Body Stage** | [*How to Speak So That People Want to Listen* — Julian Treasure](https://www.youtube.com/watch?v=eIho2S0ZahI) | TED | Wide vocal pitch/pace variety (`S1`, `S2`, `S4`) and full-body gesture activity timeline (`B1`). |
| **2. Full-Body Stage + Prop** | [*How Great Leaders Inspire Action* — Simon Sinek](https://www.youtube.com/watch?v=qp0HIF3SfI4) | TED | Full-stage delivery plus flipchart prop moments (`Props / Demo / Mixed` 1-click override vs. standard framing). |
| **3. Whiteboard Standing Lecture** | [*Lec 1 \| MIT 18.06 Linear Algebra, Spring 2005*](https://www.youtube.com/watch?v=ZK3O402wf1c) | MIT OpenCourseWare | Standing chalkboard lecturer, upper body and wrists in frame, turning to the board (`TODO-12` occlusion resilience & `Props / Demo / Mixed` override). **Smoke window 32:40–35:40** (observed: gate runs `B1`; upper body in 0.974 of frames, wrists usable in 0.748 of those; a smoke observation, not a validation). |
| **4. Whiteboard Medical Lecture** | [*AIDS Defining Illnesses \| Clinical Medicine*](https://www.youtube.com/watch?v=PuVvSLVkq5k) | Ninja Nerd | Standing whiteboard delivery and dense domain terminology in verbatim ASR (`Slot A+B`). **Smoke window 23:00–26:00** (standing at the whiteboard, side-on, writing). Known gate skip: wrists usable 0.584 vs `min_wrist_visibility` 0.6 (`wrists_not_in_frame_or_low_visibility`); the threshold is not tuned to this clip. |
| **5. Screen-Only Voiceover** | [*But what is a neural network? \| Deep learning chapter 1*](https://www.youtube.com/watch?v=aircAruvnKk) | 3Blue1Brown | **Zero-body Framing Gate:** animated voiceover with no presenter. `Slot D` auto-skips `B1` (never emits fake `"0 gestures"`), logs exclusion in `"What We Did Not Assess"`, runs speech-only `S1–S4`, and serves as a future Tier 2 clean screen-share OCR case (`TODO-16`). **Smoke window 1:00–4:00** (observed: gate skips, `upper_body_not_present`; the cartoon characters are not detected as a person). |
| **6. Voiceover + Digital Board** | [*Intro to vectors & scalars* (One-dimensional motion)](https://www.youtube.com/watch?v=ihNZlp7iUHE) | Khan Academy | Handwriting on a digital blackboard with voiceover only and zero speaker in frame: clean `B1` auto-skip and slides-in-video (no PDF) non-blocking *"Drop PDF"* hint. **Smoke window 1:00–4:00** (observed: gate skips, `upper_body_not_present`). |
| **7. PiP Corner Webcam + Demo** | [*How I use LLMs* — Andrej Karpathy](https://www.youtube.com/watch?v=EWvNQjAaOHw) | Andrej Karpathy | Small corner PiP webcam (wrists mostly off-frame) over a live screen demo: `Slot D` auto-skips `B1` instead of outputting fake `"0 gestures"`, logs exclusion, and treats screen as live demo (not static slides). |
| **8. Cutout / Greenscreen Host** | [*Reinforcement Learning with GRPO, Clearly Explained!!!*](https://www.youtube.com/watch?v=4XqexiQSx_Y) | StatQuest with Josh Starmer | Cutout/greenscreen/corner host overlaid on dense visual slides: validates chroma/foreground edges and wrist/upper-body visibility gating inside `Slot D` (`TODO-12`). |
| **9. Classroom Lecture + Companion PDFs** | [*MIT 6.S191: Language Models and New Frontiers* — Alexander Amini](https://www.youtube.com/watch?v=ev7cLSd-ySE) | MIT 6.S191 | Podium/stage speaker paired with official public companion lecture PDFs at https://introtodeeplearning.com — end-to-end **Track A** static PDF (`Slot E1`: `D1a`, `D1c`; optional `D1b`) + **Track B** auto audio-to-PDF DTW sync (`Slot E2`: `D2`, zero manual timestamps; `TODO-16`). |
| **3x. Extra: Whiteboard (slide deck)** | [*Anatomy of the Abdomen \| Quadrants, Regions, and Planes*](https://www.youtube.com/watch?v=Qj4WqjLxmg4) | Ninja Nerd | Kept as an extra case, no longer archetype 3: the video is a slide deck with a small corner face bubble, with no standing whiteboard speaker (wrists usable on 0.00 of upper-body frames in every 10 s bucket), so the gate cannot run `B1`. Still a useful corner-bubble case. |
| **5x. Extra: Presenter on screen** | [*Applications of Machine Learning*](https://www.youtube.com/watch?v=Y6r4ugWH-EQ) | Neso Academy | Kept as an extra case, no longer archetype 5: the presenter is on screen for the whole video (person 0.8–1.0 in every 10 s bucket), so it is not a zero-body clip. |
| **6x. Extra: Presenter on screen** | [*Reinforcement Learning*](https://www.youtube.com/watch?v=oXxAufa6EEQ) | Neso Academy | Kept as an extra case, no longer archetype 6: same format as 5x, presenter on screen throughout (person 0.9–1.0 in every 10 s bucket). |

---

## Expected Pipeline Behavior Matrix

| Archetype | Auto-Inferred Route (MVP) | `Slot D` Auto Framing Gate (`B1`) | Slide Tracks (`Slot E1` / `Slot E2`) | Required `"What We Did Not Assess"` Note |
| :--- | :--- | :--- | :--- | :--- |
| **Full-Body Stage (1–2)** | `No-Deck` (unless PDF supplied) | **Run `B1`** (wrists/upper body visible) | Skipped (no PDF) | No overall grade; no slides assessed |
| **Whiteboard Lecture (3–4)** | `No-Deck` (or 1-click `Props / Demo / Mixed`) | **Run `B1` w/ occlusion handling** (or skip in override) | Skipped (live whiteboard — never OCR'd) | Whiteboard/props not graded; occlusion noted if triggered |
| **Screen-Only Voiceover (5–6)** | `No-Deck` + non-blocking *"Drop PDF"* hint | **Auto-skip `B1`** (zero body; never emit `"0 gestures"`) | MVP skips; Tier 2 optional screen-share OCR (`M2` Exp) | Body gestures skipped (no speaker visible); slide PDF not provided |
| **PiP Webcam + Demo (7)** | `No-Deck` (live screen demo) | **Auto-skip `B1`** (wrists cropped / box below threshold) | Skipped (live app/code demo — never static deck) | Body gestures skipped (cropped PiP frame); live demo not graded |
| **Cutout / Greenscreen (8)** | `No-Deck` + non-blocking *"Drop PDF"* hint | **Run `B1` if wrists visible; else auto-skip** (`TODO-12`) | Skipped unless companion PDF supplied | Note chroma/framing gate outcome; slide PDF not provided |
| **Classroom + Companion PDF (9)** | `Deck-Based` (PDF uploaded once) | **Run `B1`** (test podium occlusion in `TODO-12`) | **Track A** (`D1a`, `D1c`) + optional **Track B** (`D2` auto DTW) | No overall grade; `D3`/`D4` non-graded notice |
