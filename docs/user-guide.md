# AI Presentation Coach: user guide

AI Presentation Coach looks at a recording of a practice talk on your computer and gives back a **practice profile**: a timeline of what happened, measurements with research context, and optional AI-written notes. It describes what happened. It does **not** give a grade or an overall score, and it doesn't claim to make you a better speaker. What you change is up to you.

This guide is for **v0.1.1** (Windows).

---

## 1. What you need

- **Windows 10 or 11, 64-bit.**
- **About 7 GB of free disk space:** about 1.5 GB for the app and about 5 GB for the AI models.
- **16 GB of RAM recommended.** A run can use about 9 GB while it measures.
- **Time:** measuring is slow. A 90-second clip takes roughly 8-10 minutes; a 3-minute talk about 20 minutes.
- **A practice recording:** MP4, MOV, M4V, MKV or WebM video. Audio-only files aren't accepted. Optionally, your slides as a **PDF**.
- **Optional:** an API key from Anthropic (Claude), OpenAI, Google Gemini or OpenRouter, if you want AI-written notes. Without a key you still get every measurement.

---

## 2. Install

1. Open the repository's **Releases** page on GitHub and download `AI-Presentation-Coach-Setup-0.1.1.exe` from the latest release.
   - Prefer no installer? Download `AI-Presentation-Coach-0.1.1-portable.zip`, unzip it anywhere, and start `AI Presentation Coach.exe` inside it.
2. Run the installer. It installs for your user only, so it doesn't need administrator rights.
3. **Windows may warn you** ("Windows protected your PC"), because the installer isn't code-signed yet. Click **More info**, then **Run anyway**, but only if you downloaded it from this repository's Releases page.
4. On the last page you can tick **Download the AI models now** (about 5 GB). If you leave it unticked, the app downloads them the first time it needs them.
   - One model, CrisperWhisper, is licensed **CC-BY-NC-4.0: non-commercial use only.**
   - The models are saved in your user folder (`%LOCALAPPDATA%\ai-presentation-coach\models`), not in the install folder, so reinstalling or updating doesn't download them again.
5. Start the app from the Start Menu: **AI Presentation Coach**.

> Start the app **once**. Starting it again while it's open opens a second copy.

---

## 3. Upload a practice talk

1. On **Home**, drop your recording onto the dashed box, or click **Choose a recording**. You can also click **Upload a talk** at the top.
2. **Consent and storage.** Read what leaves your computer and what the tool does not do. Tick **I have consent from the person recorded** (needed when the recording shows someone else), then click **Continue to upload**.
   - Want no AI service at all? Tick **Metrics only** here (see section 6).
3. **Tell us about this practice:**
   - **Recording:** the file you chose. Use **Change** to pick another.
   - **Setting:** Class, Pitch, Lab / research, or Other. This changes which research notes apply.
   - **Slides (optional):** **Add a PDF** of your deck to get slide measurements.
   - **Besides your voice (optional, only without a PDF):** Props, Demo or Mixed, if you're mostly not facing the camera or you're handling objects. The app then skips the body measurements and says why.
   - **Goal or rubric (optional):** type a goal (for example "Clear structure and a call to action"), or attach a rubric file (.txt, .md or .pdf). The rubric file is read on your computer and isn't kept.
4. **Checklist (optional, needs an AI key):** click **Suggest checklist**. The AI turns your goal into yes/no items tagged *AI-assisted, unvalidated*. Edit, delete or add items, then click **Approve checklist**. Only an approved checklist is used. This can take from a few seconds to a few minutes.
5. Click **Analyse talk**. The progress page lists each step (reading the video, writing down what you said, pace and pauses, pitch and loudness, gestures and facing, slides, checking what can be reported, AI notes, saving). You can leave the window open; the profile opens by itself when it's ready.

---

## 4. Read your practice profile

- **"Not a grade · no overall score"**: the profile describes what happened; there is no single number.
- **Timeline:** pace, pitch, loudness, facing the camera, pauses and other events laid out over the length of the talk. Click a point to look closer at that moment.
- **Measurements:** each card shows what was measured, plus two labels:
  - an **evidence tier (E1-E4)**: how settled the research behind the measure is;
  - a **measurement status (M2)**: the measurement hasn't yet been checked against human raters.

  Click a card for the detail panel: what happened, the research context and its limits, ending with *"Whether it matters for your audience is your call."*
- **Notes (only with an AI key):** short observations with a timestamp and a quote from your transcript, tagged **AI-written, unvalidated**. Treat them as prompts for reflection, not verdicts.
- **Your checklist:** each approved item is marked **Observed** or **Not clearly observed**, with times. It is never scored.
- **Slides (with a PDF):** words per slide and other slide measurements, with their research context.
- **What we did not assess:** what the profile leaves out and why, for example measurements that were switched off, or body movement when your hands weren't visible.
- **Save as PDF** or **Download JSON** (top right) keeps a copy. The JSON download can take about 30 seconds to appear in your Downloads folder.

> Profiles are kept only **until you close the app**; Home lists them under **Your profiles**. Save a PDF or JSON copy if you want to keep one.

---

## 5. Settings: AI notes with your own key

1. Click **Settings** at the top.
2. Pick an **AI provider** and paste your API key, then click **Save key** (or **Replace key**).
3. Click **Test key**. It sends one tiny request; nothing from your recordings is sent. You should see *"Key works."*
4. **Clear key** removes it. The key is stored on your computer and is never shown again; Settings shows only its last 4 characters.

The AI service gets your **transcript and metric summaries** (never the video or audio) to write the notes and mark the checklist.

---

## 6. Privacy, in plain terms

- **Measuring happens on your computer.** By default the recording is **deleted after measuring**.
- **AI notes are optional.** With a key, the transcript and metric summaries go to the provider you chose.
- **Metrics-Only mode** (Settings → Privacy, or on the consent page) turns the AI service off. You get measurements only, and the setting is remembered after a restart.
- **Usage statistics:** the body-movement library (Google MediaPipe) sends Google usage statistics each time it runs, **in every mode, Metrics-Only included**. This version can't switch that off.
- The tool does **not** do face recognition, identity tracking, emotion or demographic inference, or leaderboards.

---

## 7. Troubleshooting

| What you see | What to try |
|---|---|
| **Test key** says the provider declined the request | Check the key was copied in full, the account has credit, and the right provider is selected. Then click **Test key** again. |
| No **Notes** section in the profile | No key is saved, Metrics-Only is on, or the AI service returned an error. Check Settings, then run the talk again. |
| "Drafting…" sits there for minutes | Suggest checklist waits for the AI service and has no cancel yet. Give it a few minutes. |
| Gestures say "not assessed" | Your hands weren't reliably in frame. Film from the waist up with your hands visible. |
| The file is refused | Use MP4, MOV, M4V, MKV or WebM. Audio-only files aren't supported. |
| Two app windows | You started it twice. Close one. |
| A run is very slow | That's expected for now (about 8-10 minutes for a 90-second clip). Close other heavy programs. |

---

## 8. Update or uninstall

- **Update:** run the newer installer. Your models and settings are kept.
- **Uninstall:** **Settings → Apps → Installed apps → AI Presentation Coach → Uninstall.**
- Uninstalling removes the app but **keeps your data folder**: `%LOCALAPPDATA%\ai-presentation-coach` (AI models, settings and local app data).
  - To remove everything, click **Clear key** in Settings before uninstalling, then delete that folder by hand (paste the path into File Explorer's address bar).
