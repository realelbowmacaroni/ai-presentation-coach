# Smoke-test harness

`smoke.py` runs the pipeline over a local list of clips and prints a pass/fail
summary per clip with per-metric event counts. It is a crash and gating check,
not a benchmark: it never computes an overall grade and prints no threshold
judgments. Clip categories follow the archetypes in
[`docs/specs/test-videos.md`](../../docs/specs/test-videos.md).

## Run

From the repository root, with the backend installed (`pip install -e .[dev]`
in `app/backend`):

```
python app/eval/smoke.py --help
python app/eval/smoke.py --fake                       # no models, no media (CI-capable)
python app/eval/smoke.py --self-test                  # leak and safety self-test
python app/eval/smoke.py --clips my-clips.txt         # real slots, Metrics-Only
python app/eval/smoke.py --clips my-clips.txt --byok  # explicit opt-in to the text LLM
```

## Clip list

One path per line, optional `#` comments, optional `<path><TAB><category>`.
Categories: `full-body-stage`, `full-body-stage-prop`, `whiteboard-lecture`,
`screen-only-voiceover`, `voiceover-digital-board`, `pip-webcam-demo`,
`cutout-greenscreen`, `classroom-companion-pdf`, `unfiltered-self-clip`;
anything else is reported as `unknown`. Positional paths are also accepted.

Keep the list file and the clips outside version control. There is no default
list name: always pass `--clips` explicitly, and keep the file somewhere
untracked (the repo does not ignore a `*.local.txt` name).

## Safety and privacy

- Each clip is copied into a private temporary directory and the pipeline runs
  on the copy, so the pipeline's raw-media auto-delete can only remove the copy.
  The originals are never modified or deleted.
- Clips are labelled `clip-01`, `clip-02`, ... in the table and the summary. No
  path or file name is printed or written unless `--include-paths` is passed.
- The summary JSON (`--summary <path>`, default: the system temp directory)
  holds per-clip category, pass/fail, event counts per metric, the count of
  "What We Did Not Assess" entries, and runtime. Do not write it into a tracked
  folder.
- Real mode is Metrics-Only (no third-party egress) unless `--byok` is given.
- Pass means the pipeline returned a UI payload with `overall_score` null and no
  exception. A failed clip reports the exception type only.

## Self-test

`--self-test` runs the harness in `--fake` mode on synthetic temporary inputs
and exits 0 only if the summary file contains no input path, file name or parent
directory, and the original input files still exist afterwards.
