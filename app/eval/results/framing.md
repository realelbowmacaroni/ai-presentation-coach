# Framing gate run per category (B1)

**Status: One run recorded on 2026-11-30. Every metric stays M2 / Experimental. This is a smoke check of the framing gate, not a V1 validation.**

Issue #45 [1.E2]. The archetypes and the expected behaviour are in [test-videos.md](../../../docs/specs/test-videos.md) (smoke-test batch and behaviour matrix). The harness is described in [app/eval/README.md](../README.md).

## Setup

- Pipeline from `dev` at commit 2b2349e, real bundle with embedded Python 3.12.
- Pose model: MediaPipe Pose Landmarker lite through Slot D, installed by `install_models.py`. `COACH_MODELS_DIR` was set because of bug #109.
- Clips: a 3-minute excerpt (1:00 to 4:00) of each archetype in test-videos.md, 720p H.264. The clips were kept outside the repo and deleted after the run.
- Mode: Metrics-Only, no outside services. `overall_score` was `null`.

## Result per category

| # | Archetype | Expected (matrix) | B1 outcome | Logged reason | Frames sampled | Matches matrix? |
| :-: | :--- | :--- | :--- | :--- | :-: | :--- |
| 1 | Full-Body Stage | Run B1 | Skipped | `upper_body_not_present` | 4501 | No, see #110 |
| 2 | Full-Body Stage + Prop | Run B1 | Ran | none | 5395 | Yes |
| 3 | Whiteboard Standing Lecture | Run B1 with occlusion handling | Skipped | `wrists_not_in_frame_or_low_visibility` | 5395 | No, see #110 |
| 4 | Whiteboard Medical Lecture | Run B1 with occlusion handling | Skipped | `upper_body_not_present` | 5395 | No, see #110 |
| 5 | Screen-Only Voiceover | Auto-skip B1 | Skipped | `wrists_not_in_frame_or_low_visibility` | 5401 | Yes (reason wording, see #110) |
| 6 | Voiceover + Digital Board | Auto-skip B1 | Skipped | `wrists_not_in_frame_or_low_visibility` | 5401 | Yes |
| 7 | PiP Corner Webcam + Demo | Auto-skip B1 | Skipped | `wrists_not_in_frame_or_low_visibility` | 5395 | Yes |
| 8 | Cutout / Greenscreen Host | Run if wrists visible, else auto-skip | Skipped | `upper_body_not_present` | 4317 | Yes (skip branch) |
| 9 | Classroom Lecture + Companion PDF | Run B1 | Ran | none | 5395 | Yes |

Six of nine rows match the matrix. Three do not (rows 1, 3 and 4); they are tracked in #110.

## Confirmed for #45

- Screen-only (row 5) and cropped PiP (row 7) both skip B1.
- The run's "What We Did Not Assess" list contains this line: "Gesture and hand movement (B1) were not assessed: your hands were not reliably in the frame (wrists_not_in_frame_or_low_visibility)."
- No "0 gestures" event was emitted for any skipped clip.
- `overall_score` was `null`. No composite grade was shown.

## Issues found during this run

- **#108:** the speech models were loaded from the Hugging Face Hub instead of the installed folder, and were reloaded for every clip.
- **#109:** the gesture slot has no default models folder. `default_slots()` suppresses the error, so B1 silently never runs unless `COACH_MODELS_DIR` is set.
- **#110:** three archetypes did not match the matrix (rows 1, 3 and 4: full-body or whiteboard clips where B1 was skipped), the skip reason wording for row 5 differs from the matrix, and the "What We Did Not Assess" wording needs a fix for clips with no speaker in frame.

## How to reproduce

1. Install the models: `python app/packaging/models/install_models.py`.
2. Build the bundle, or run `pip install -e app/backend[speech,vision]`.
3. Set `COACH_MODELS_DIR` to the installed models folder until #109 is fixed.
4. Make a clip list outside the repo (one clip path per line; a line may be `<path>` then a TAB then a category). Cut a 3-minute excerpt (1:00 to 4:00) of each archetype.
5. Run `python app/eval/smoke.py --clips <list>` from the repository root.
6. The harness summary holds event counts only. The B1 skip reason was read from the pipeline's "What We Did Not Assess" list and the Slot D track, not from the summary.
7. Delete the clips, the list and any summary when done.

## Limits

- One 3-minute window per video; a different window may frame differently.
- The footage is edited public footage (cuts, camera changes), not unedited talks.
- One run on one machine setup. Results may differ with another pose model or threshold set.
- This is not a validation. All metrics stay M2 until human-grounded V1 checks pass. Whether these outcomes matter for your audience is your call.
- No claim is made that the tool improves speaking.
