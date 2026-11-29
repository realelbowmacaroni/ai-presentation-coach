# DIY filler count check (S3)

**Status: Template — no clips counted yet. S3 stays M2 / Experimental; this is a quick check, not a V1 validation.**

Part of `TODO-05` in [blockers.md](../../../docs/specs/blockers.md). Clip ideas are in [test-videos.md](../../../docs/specs/test-videos.md). The harness is described in [app/eval/README.md](../README.md).

## Purpose

This check compares a person's hand count of "um" and "uh" with the S3 filler output from the verbatim speech engine (CrisperWhisper v1 through Slot A+B, as decided in issue #17). Use 2 or 3 unedited clips of 1 to 2 minutes with real speakers. At least one clip should be Filipino English. The goal is to see whether S3 drops fillers or invents them on these clips. It does not show that the tool is accurate, and it says nothing about helping anyone speak better.

## Steps for the owner

1. **Record the clips.** Make 2 or 3 unedited clips of 1 to 2 minutes. Use real speakers who agreed to be recorded. Keep the clips outside this repository.
2. **Install the models** (first run downloads the speech models; nothing is committed):

   ```
   python app/packaging/models/install_models.py --only A+B
   ```

3. **Write a clip list outside the repo.** One clip path per line. Lines starting with `#` are comments. A line may also be `<path>` then a TAB then a category; use `unfiltered-self-clip` for these clips. Example line: `<path-to-clip>` TAB `unfiltered-self-clip`.
4. **Run the harness** from the repository root, writing the summary outside the repo:

   ```
   python app/eval/smoke.py --clips <list> --summary <summary.json>
   ```

   The run is Metrics-Only by default (no outside services). Clips are labelled `clip-01`, `clip-02`, `clip-03` in the order of the list.
5. **Read the S3 count from the summary JSON.** Open `<summary.json>` and find the clip row (`clip-01`, ...). In `metric_counts`, the `S3` number is the filler events plus one summary event, because the S3 analyzer adds one summary event last (see `detect_fillers` in `app/backend/src/coach/analyzers/fillers.py`). So:

   > detected filler count = `S3` − 1

   If the row has no `S3` key, S3 was blocked or not run for that clip (for example the verbatim engine was not available). Write `—` and note it under the clip table; do not hand-fill a number.
6. **Hand-count** each clip (see below), then fill the tables.
7. **Delete the clips, list and summary** when done (see the privacy box).

### Known gap: timestamps

The smoke summary only holds event counts per metric. It has no per-filler timestamps. So the count columns can be filled from the summary alone. The `matched`, `missed` and `hallucinated` columns need the detected timestamps, which the harness does not print. If they are not available, fill only `hand count` and `detected (S3)` and leave the other three as `—`. Say so in the Conclusion.

## How to hand-count

- Listen to the clip once, at normal speed.
- Count only "um"/"uh"-family tokens from the config lexicon `fillers.lexicon` in [thresholds.yaml](../../config/thresholds.yaml): um, uh, erm, er, ah, hmm, mm, uhm, umm, uhh. Do not count other words or false starts.
- Write down the time of each one (mm:ss) as you go. This lets missed and invented fillers be matched later.
- **Matching (chosen method detail for this quick check):** a detection within ±0.5 s of a hand mark counts as a match. One hand mark matches at most one detection.
- Definitions: **matched** = hand mark with a detection within ±0.5 s. **missed** = hand mark with no detection. **hallucinated** = detection with no hand mark.

## Clip 1

| Item | Value |
| :--- | :--- |
| Clip label | clip-01 |
| Length | — |
| Accent / variety | — |
| Recording setup | — |

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| — | — | — | — | — |

## Clip 2

| Item | Value |
| :--- | :--- |
| Clip label | clip-02 |
| Length | — |
| Accent / variety | — |
| Recording setup | — |

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| — | — | — | — | — |

## Clip 3

| Item | Value |
| :--- | :--- |
| Clip label | clip-03 |
| Length | — |
| Accent / variety | — |
| Recording setup | — |

| hand count | detected (S3) | matched | missed | hallucinated |
| :---: | :---: | :---: | :---: | :---: |
| — | — | — | — | — |

## Conclusion

*To be written after counting.* Follow the §3.7 wording pattern: report what happened (the counts per clip and how many were matched, missed or invented), state the caveat (2 or 3 short clips, a few speakers, hand counts by one listener, S3 stays M2 / Experimental, not a V1 validation), and leave the decision to the owner. Do not write a verdict on the engine and do not set a numeric target.

## Privacy

> - No audio, video or transcripts of private speakers in this file.
> - No file names or local paths in this file. Use `clip-01` style labels only.
> - Clips, the clip list and the summary JSON stay outside version control.
> - Delete the clips, the list and the summary after the check.
