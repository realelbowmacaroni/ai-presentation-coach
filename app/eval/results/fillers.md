# DIY filler count check (S3)

**Status: Done for 2 clips (one listener). S3 stays M2 / Experimental; this is a quick check, not a V1 validation.**

Part of `TODO-05` in [blockers.md](../../../docs/specs/blockers.md). Clip ideas are in [test-videos.md](../../../docs/specs/test-videos.md). The harness is described in [app/eval/README.md](../README.md).

## Purpose

This check compares a person's hand count of "um" and "uh" with the S3 filler output from the verbatim speech engine (CrisperWhisper v1 through Slot A+B, as decided in issue #17). Use 2 or 3 unedited clips of 1 to 2 minutes with real speakers. At least one clip should be Filipino English. The goal is to see whether S3 drops fillers or invents them on these clips. It does not show that the tool is accurate, and it says nothing about helping anyone speak better.

## Method used

The run was on `dev` at commit `2b2349e` (real bundle), in Metrics-Only mode. S3 used CrisperWhisper v1 (verbatim) and faster-whisper large-v3-turbo through Slot A+B. S3 stays M2 / Experimental.

1. **Clips.** Two 2-minute excerpts (minute 2:00 to 4:00) of two public conference talks (TEDx) by Filipino English speakers, recorded on stage microphones. They are labelled `clip-01` and `clip-02`.
2. **Detections and timestamps.** The smoke summary (`app/eval/smoke.py`) only holds counts per metric, so a separate local probe script, run outside the repo, called the same S3 filler finder (`find_fillers` in `app/backend/src/coach/analyzers/fillers.py`) on the verbatim transcript and printed each filler's time. The detected counts in the tables come from that probe.
3. **Matched and hallucinated.** For each detection, the listener played a 3-second snippet centred on the detection time and answered yes (an um/uh is audible) or no. Yes = matched. No = hallucinated.
4. **Hand count.** One listener (the owner) played each whole clip once at normal speed and pressed a button at each um/uh heard. Missed = hand count minus matched.
5. **Cleanup.** The clips and snippets were deleted after the check (see the privacy box).

### Deviation from the +/-0.5 s rule

Button presses lag the sound by roughly 0.5 to 1.7 s (reaction time). So press times were not matched to detections with a +/-0.5 s window. The snippet yes/no answers were used for matching instead. The two clip-02 presses with no nearby detection (around 1:16 and 1:20 clip time) are counted as missed. This is a limitation: matching rests on one listener's snippet answers, not on timed marks.

## How to hand-count

- Listen to the clip once, at normal speed.
- Count only "um"/"uh"-family tokens from the config lexicon `fillers.lexicon` in [thresholds.yaml](../../config/thresholds.yaml): um, uh, erm, er, ah, hmm, mm, uhm, umm, uhh. Do not count other words or false starts.
- Press a button (or write the time, mm:ss) at each one as you go.
- **Matching (as actually done, see "Deviation" above):** a detection is matched when the listener hears an um/uh in a 3-second snippet centred on it.
- Definitions: **matched** = detection where the listener hears an um/uh in the snippet. **missed** = hand count minus matched. **hallucinated** = detection where the listener hears no um/uh.

## Clip 1

| Item | Value |
| :--- | :--- |
| Clip label | clip-01 |
| Length | 2 minutes (minute 2:00 to 4:00 of a public talk) |
| Accent / variety | Filipino English |
| Recording setup | Stage microphone |

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| 3 | 5 | 3 | 0 | 2 |

Note: the speaker often used "right" as a filler. It was not counted, because only um/uh-type sounds are counted.

## Clip 2

| Item | Value |
| :--- | :--- |
| Clip label | clip-02 |
| Length | 2 minutes (minute 2:00 to 4:00 of a public talk) |
| Accent / variety | Filipino English |
| Recording setup | Stage microphone |

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| 10 | 8 | 8 | 2 | 0 |

## Clip 3

Not counted. The issue allows 2 or 3 clips, and two Filipino English clips were used.

## Totals (both clips)

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| 13 | 13 | 11 | 2 | 2 |

## Conclusion

On clip-01, S3 marked 2 spots where the listener heard no filler. On clip-02, S3 missed 2 fillers the listener heard. Over both clips, 11 of the 13 fillers the listener heard were matched by a detection. This is a small check: two short clips, two speakers, one listener, and matching by 3-second snippet answers instead of timed marks. It is not a V1 validation, and S3 stays M2 / Experimental. Whether these results change how S3 is used is the owner's call.

## Privacy

> - No audio, video or transcripts of private speakers in this file.
> - No file names or local paths in this file. Use `clip-01` style labels only.
> - Clips, the clip list and the summary JSON stay outside version control.
> - Delete the clips, the list and the summary after the check. The clips and snippets used here were deleted after the check.
