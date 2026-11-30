# AI Presentation Coach v0.1.0-mvp release notes

This is the first MVP release. It is early software. The Windows installer and
launcher are still being finished, so some steps below describe the intended flow
and may differ slightly in the build you download. Where something is not built
yet, this page says so.

## What it does

You give it a recording of a talk (an uploaded or recorded video or audio file,
and optionally your slide PDF). It analyzes the recording on your computer and
shows a **profile of what happened in the talk**: timestamped events and
measurements for speech, delivery, body language (if you are visible), and slides
(if you supply a PDF).

Each metric carries two labels:

- **Research evidence tier (`E1` to `E4`):** how strong the published research
  behind the metric is.
- **Local measurement status (`M1` to `M3`):** how far we have checked that the
  detector works on real recordings.

Findings follow one pattern: what happened, the research context and its caveats,
then the decision left to you. Whether it matters for your audience is your call.

Any prose written by a language model is tagged "AI-written, unvalidated". Any
checklist produced with AI help is tagged "AI-assisted, unvalidated".

## What it does not do

- **No overall grade.** It never produces a single score, letter or ranking for a
  talk. The overall score field is always empty by design.
- **No claim of benefit.** This release makes no claim that using the tool
  changes how well you speak or how often you use filler words. It reports what
  it detected. Nothing more.
- **No targets or verdict labels** on research-limited metrics. You will not see
  "aim for N" figures or pass/fail wording on them.
- **No validated detectors yet.** Every detector in this release is at
  measurement status `M2`: it runs, but it has not yet been checked against
  human-labelled recordings of our own. Treat results as experimental.
- **Unreliable detectors are blocked.** A detector rated `M3` (known to be
  unreliable) never reaches the screen. In particular, stock or prompted Whisper
  is never used to find filler words, because it keeps only a small share of
  them. A verbatim model is used for that instead (see the model list below).

### What We Did Not Assess

Every result page ends with a "What We Did Not Assess" section. It lists what the
tool skipped or cannot judge for your recording, for example:

- that there is no overall grade;
- gesture tracking, when your hands are not clearly visible (it is skipped, never
  reported as "0 gestures");
- slide feedback, when no slide PDF was provided;
- anything else that was off, unavailable or not reliable enough for this run.

The list changes with your recording and settings, and it is always shown.

## Quickstart: bring your own key (BYOK)

The app does not ship with any cloud service credentials. You choose how much, if
anything, leaves your computer.

1. **Metrics-Only mode (no AI or filler services).** Turn it on in settings. The
   app then makes no calls to AI or filler-detection services. You get the
   locally computed profile and nothing else. No account or key is needed.
2. **Bring your own API key.** In settings, add a key for a text language-model
   provider of your choice. It is used only for the optional written summary, and
   that text is tagged "AI-written, unvalidated". An optional filler-word
   flagging API can also be added as an alternative. Your key stays on your
   machine and is never part of this repository.

You can switch between the two at any time. Leaving the key blank keeps the AI service off.

## First run: AI model download

The speech and body-language models are **not bundled** in the installer. They
are downloaded once, from their publishers, into a per-user folder (on Windows,
under your local app data folder, in `ai-presentation-coach\models`). The
`COACH_MODELS_DIR` environment variable can point elsewhere.

You can do this in two ways:

- the app's first-run downloader, or
- the AI model installer script, `app/packaging/models/install_models.py`
  (needs Python 3.12 and `pyyaml`). Run `python install_models.py --list` to
  preview, then `python install_models.py` to install. It asks before it
  downloads.

The installer shows each model's size and licence first, resumes interrupted
downloads, and checks every file against a pinned hash before keeping it. A
file that fails the check is deleted. Use `--verify` to re-check installed files
without the network. The full list lives in `app/config/models.yaml`.

| Model | Used for | Download size | Licence |
|-------|----------|---------------|---------|
| faster-whisper large-v3-turbo | word timestamps (speech pace, pauses) | about 1.6 GB | MIT |
| CrisperWhisper v1 (`nyrahealth/CrisperWhisper`) | verbatim filler words | about 3.2 GB | CC-BY-NC-4.0 |
| MediaPipe Pose Landmarker (lite) | body posture and movement | about 6 MB | Apache-2.0 |
| MediaPipe Hand Landmarker | hand gestures | about 8 MB | Apache-2.0 |

Plan for roughly 4.9 GB of disk space and the same amount of download.

**Licence note:** CrisperWhisper is licensed CC-BY-NC-4.0, which bars commercial
use. The installer warns you before downloading it. Do not use this release in a
commercial product or service. Other parts of the analysis (audio extraction,
voice analysis, PDF reading) are tools, not downloaded models.

After the models are in place the analysis runs offline. Only the optional BYOK
text features need the network.

## Windows SmartScreen warning

The v0.1.0-mvp installer is **not code-signed**. Windows SmartScreen may show
"Windows protected your PC" when you run it. That is expected for unsigned
software, not proof that something is wrong, but treat it with care:

1. Download the installer **only from this repository's GitHub Releases page**:
   https://github.com/realelbowmacaroni/ai-presentation-coach/releases
   Do not use copies from other sites or messages.
2. If SmartScreen appears, click **More info**, check the file name, then click
   **Run anyway**.
3. Optional: check the file before running it. In PowerShell:
   `Get-FileHash .\<installer-file-name>.exe -Algorithm SHA256`
   Compare the result with the SHA-256 value on the release page, if one is
   published for that release. If they differ, do not run the file.

## Privacy defaults

- **Raw media is deleted by default.** Uploaded or recorded video and audio are
  removed automatically once local feature extraction finishes. Only the
  timestamped JSON events (and isolated shadow ratings used for internal checks,
  which are never shown) are kept.
- **Local first.** Analysis runs on your computer. In Metrics-Only mode no AI or
  filler-detection service is used; see the MediaPipe note under Known limits.
- **Things the tool does not do, by design:** face recognition, identity
  tracking, demographic inference, emotion inference, opaque text-style scores,
  or cross-user leaderboards.
- Recordings and API keys are never committed to this repository.

## Known limits of this release

- Installer and launcher are in progress; the exact first-run screens may change.
- All detectors are `M2`. Local human-grounded validation has not been completed.
- Some recording setups (for example a small corner webcam, a screen-only
  voiceover, or a whiteboard talk) cause body or slide analysis to be skipped.
  This is reported under "What We Did Not Assess".
- **Google MediaPipe usage statistics.** The body-movement step uses Google
  MediaPipe 1.2.3, which sends Google usage statistics (for example which feature
  ran, the operating system and the Python version) each time it runs, including
  in Metrics-Only mode. This version cannot switch it off.

## Where to read more

- [README](../../README.md)
- [System flow](../../docs/architecture/system-flow.md)
- [Grading and data](../../docs/architecture/grading-and-data.md)
- [Research references](../../docs/research/references.md)
- [Model installer README](models/README.md)
- [Known blockers](../../docs/specs/blockers.md)
