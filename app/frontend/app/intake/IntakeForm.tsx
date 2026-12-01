"use client";

import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent, FormEvent } from "react";
import { ApiError, extractRubric, submitIntake } from "../../lib/api";
import { clearPendingUpload, peekPendingUpload } from "../../lib/pendingUpload";
import type { IntakeRequest, IntakeResponse, Setting } from "../../lib/api";
import {
  VIDEO_ACCEPT,
  VIDEO_TYPES_LABEL,
  VISUAL_AIDS,
  formatBytes,
  inferTalkType,
  isMedia,
  isPdf,
  profileIncludes,
  unsupportedMediaMessage,
} from "./infer";
import Icon from "../../components/icons/Icon";
import type { IconName } from "../../components/icons/Icon";
import CriteriaEditor from "./CriteriaEditor";
import type { VisualAids } from "./infer";
import styles from "./intake.module.css";

export interface IntakeFormProps {
  submit?: (req: IntakeRequest) => Promise<IntakeResponse>;
  onDone?: (sessionId: string) => void;
  /** Metrics-Only mode (no AI or filler services): the checklist is never drafted. */
  metricsOnly?: boolean;
  /** The saved "keep the video" setting from Settings; sent with the upload. */
  keepMedia?: boolean;
  /** Called after a successful upload (the page uses it to use up this consent). */
  onUploaded?: () => void;
}

const SETTINGS: { value: Setting; label: string; hint: string; icon: IconName }[] = [
  { value: "class", icon: "graduation-cap", label: "Class", hint: "Coursework or lectures" },
  { value: "pitch", icon: "presentation", label: "Pitch", hint: "Selling an idea" },
  { value: "lab", icon: "flask-conical", label: "Lab / research", hint: "Talks about findings" },
  { value: "other", icon: "ellipsis", label: "Other", hint: "Anything else" },
];

export function plainError(err: unknown): string {
  if (err instanceof ApiError && err.status === 413) {
    return "That file is too large to upload. Try a shorter or smaller recording.";
  }
  // The server's own plain-language reason, e.g. "The goal or rubric is too long."
  if (err instanceof ApiError && err.status === 422 && err.detail) {
    return `${err.detail} Nothing was analysed.`;
  }
  if (err instanceof ApiError && err.status && err.status >= 400 && err.status < 500) {
    return "The upload was not accepted. Check the files and try again.";
  }
  return "Something went wrong while uploading. Nothing was analysed. Please try again.";
}

function defaultSubmit(req: IntakeRequest): Promise<IntakeResponse> {
  return submitIntake(req);
}

export default function IntakeForm({
  submit = defaultSubmit,
  onDone,
  metricsOnly = false,
  keepMedia = false,
  onUploaded,
}: IntakeFormProps) {
  // A recording dropped on the home page arrives here after the consent step.
  const [video, setVideo] = useState<File | null>(() => {
    const dropped = peekPendingUpload();
    return dropped && isMedia(dropped) ? dropped : null;
  });
  useEffect(() => clearPendingUpload, []);
  const [pdf, setPdf] = useState<File | null>(null);
  const [aids, setAids] = useState<VisualAids | null>(null);
  const [setting, setSetting] = useState<Setting>("class");
  const [goal, setGoal] = useState("");
  const [approvedCriteria, setApprovedCriteria] = useState<string[] | null>(null);
  const [reading, setReading] = useState(false);
  const [rubricStatus, setRubricStatus] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const videoInput = useRef<HTMLInputElement | null>(null);
  const pdfInput = useRef<HTMLInputElement | null>(null);
  const rubricInput = useRef<HTMLInputElement | null>(null);

  const talkType = inferTalkType(pdf);

  function pickVideo(file: File | null) {
    if (!file) return;
    if (!isMedia(file)) {
      setError(unsupportedMediaMessage(file));
      return;
    }
    setError(null);
    setVideo(file);
  }

  function pickPdf(file: File | null) {
    if (!file) return;
    if (!isPdf(file)) {
      setError("The optional deck must be a PDF.");
      return;
    }
    setError(null);
    setPdf(file);
  }

  async function attachRubric(ev: ChangeEvent<HTMLInputElement>) {
    const input = ev.target;
    const file = input.files?.[0];
    if (!file) return;
    setReading(true);
    setRubricStatus("Reading the file…");
    try {
      const { text } = await extractRubric(file);
      if (goal.trim() && !window.confirm("Replace the text in the goal box with the text from this file?")) {
        setRubricStatus("Kept your current text.");
      } else {
        setGoal(text);
        setRubricStatus("Rubric text added. You can edit it.");
      }
    } catch (err) {
      setRubricStatus(err instanceof Error ? err.message : "The rubric file could not be read.");
    } finally {
      input.value = "";
      setReading(false);
    }
  }
  function onDrop(ev: DragEvent) {
    ev.preventDefault();
    setDragging(false);
    for (const f of Array.from(ev.dataTransfer.files)) {
      if (isPdf(f)) pickPdf(f);
      else pickVideo(f);
    }
  }

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault();
    if (!video) {
      setError("Choose a video to upload first.");
      return;
    }
    setBusy(true);
    setError(null);
    setProgress(5);
    // fetch() exposes no upload progress, so this is an indeterminate estimate.
    timer.current = setInterval(() => setProgress((p) => Math.min(90, p + 5)), 400);
    try {
      const res = await submit({
        video,
        pdf,
        consent: true, // the Upload page only renders after the consent step (consentGate)
        keepMedia: keepMedia || undefined,
        talkType,
        setting,
        deliveryOverride: talkType === "voice_only" ? aids : null,
        goal,
        metricsOnly: metricsOnly || undefined,
        approvedCriteria, // Metrics-Only keeps it as the user's own list; the server never evaluates it
      });
      setProgress(100);
      onUploaded?.();
      onDone?.(res.session_id);
    } catch (err) {
      setError(plainError(err));
      setProgress(0);
    } finally {
      if (timer.current) clearInterval(timer.current);
      setBusy(false);
    }
  }

  return (
    <form className={styles.form} onSubmit={onSubmit} aria-busy={busy}>
      {error && (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      )}

      <input
        ref={videoInput}
        className={styles.hiddenInput}
        type="file"
        name="video"
        aria-label="Video file"
        tabIndex={-1}
        accept={VIDEO_ACCEPT}
        onChange={(e) => {
          pickVideo(e.target.files?.[0] ?? null);
          e.target.value = "";
        }}
      />
      <input
        ref={pdfInput}
        className={styles.hiddenInput}
        type="file"
        name="pdf"
        aria-label="Deck as PDF"
        tabIndex={-1}
        accept="application/pdf,.pdf"
        onChange={(e) => {
          pickPdf(e.target.files?.[0] ?? null);
          e.target.value = "";
        }}
      />

      <section className={styles.step} aria-labelledby="intake-recording">
        <h2 id="intake-recording">Recording</h2>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          {video ? (
            <div className={`${styles.file} ${dragging ? styles.dragging : ""}`} data-testid="video-card">
              <span className={styles.ico}>
                <Icon name="video" size={20} />
              </span>
              <div className={styles.fileText}>
                <b>{video.name}</b>
                <small>{formatBytes(video.size)}</small>
              </div>
              <button type="button" aria-label="Change video" onClick={() => videoInput.current?.click()}>
                Change
              </button>
            </div>
          ) : (
            <div className={`${styles.drop} ${dragging ? styles.dragging : ""}`}>
              <span className={styles.ico}>
                <Icon name="video" size={20} />
              </span>
              <div className={styles.fileText}>
                <b>Drop a video file here</b>
                <small>{VIDEO_TYPES_LABEL}</small>
              </div>
              <button type="button" onClick={() => videoInput.current?.click()}>
                Choose a video
              </button>
            </div>
          )}
        </div>
      </section>

      <fieldset className={styles.step}>
        <legend>
          Setting <small>Changes which research notes apply</small>
        </legend>
        <div className={styles.pick}>
          {SETTINGS.map((s) => (
            <label key={s.value} className={styles.card}>
              <input
                type="radio"
                name="setting"
                value={s.value}
                checked={setting === s.value}
                onChange={() => setSetting(s.value)}
              />
              <Icon name={s.icon} size={20} />
              <b>{s.label}</b>
              <span>{s.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <section className={styles.step} aria-labelledby="intake-slides">
        <h2 id="intake-slides">
          Slides <small>Optional</small>
        </h2>
        {pdf ? (
          <div className={styles.file} data-testid="pdf-card">
            <span className={styles.ico}>
              <Icon name="file-text" size={16} />
            </span>
            <div className={styles.fileText}>
              <b>{pdf.name}</b>
              <small>{formatBytes(pdf.size)}</small>
              <small data-testid="talk-type">Deck talk: a PDF is attached, so slide measurements will be included.</small>
            </div>
            <div className={styles.fileActions}>
              <button type="button" aria-label="Change PDF" onClick={() => pdfInput.current?.click()}>
                Change
              </button>
              <button type="button" aria-label="Remove PDF" onClick={() => setPdf(null)}>
                Remove
              </button>
            </div>
          </div>
        ) : (
          <div className={styles.pdf}>
            <span className="muted" data-testid={video ? "talk-type" : undefined}>
              {video
                ? "No-deck talk: no PDF attached, so slide measurements are skipped."
                : "Add the deck as a PDF to include slide measurements."}
            </span>
            <button type="button" onClick={() => pdfInput.current?.click()}>
              <Icon name="file-text" size={16} />
              Add a PDF
            </button>
          </div>
        )}
      </section>

      {talkType === "voice_only" && (
        <fieldset className={styles.step}>
          <legend>
            Besides your voice <small>Optional, only asked without a PDF</small>
          </legend>
          <div className={`${styles.pick} ${styles.pickSmall}`}>
            {VISUAL_AIDS.map((o) => (
              <label key={o.value} className={styles.card}>
                <input
                  type="radio"
                  name="aids"
                  value={o.value}
                  checked={aids === o.value}
                  onChange={() => setAids(o.value)}
                />
                <b>{o.label}</b>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <section className={styles.step}>
        <h2>
          <label htmlFor="intake-goal">Goal or rubric (optional)</label>
        </h2>
        <textarea
          id="intake-goal"
          name="goal"
          rows={6}
          className={styles.goalText}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          aria-describedby="intake-goal-hint"
        />
        <p id="intake-goal-hint" className={`muted ${styles.hint}`}>
          A goal, or paste or attach a rubric (.txt, .md or .pdf). A rubric file is read on this computer and is not kept.
        </p>
        <div>
          <input
            ref={rubricInput}
            id="intake-rubric-file"
            className={styles.hiddenInput}
            type="file"
            aria-label="Attach a rubric file (optional)"
            tabIndex={-1}
            accept=".txt,.md,.pdf"
            disabled={reading}
            onChange={attachRubric}
            aria-describedby="intake-rubric-status"
          />
          <button type="button" disabled={reading} onClick={() => rubricInput.current?.click()}>
            <Icon name="file-text" size={16} />
            Attach a rubric file (optional)
          </button>
        </div>
        <p id="intake-rubric-status" role="status" aria-live="polite" className="muted">
          {rubricStatus}
        </p>

        <CriteriaEditor goal={goal} metricsOnly={metricsOnly} onApprovedChange={setApprovedCriteria} />
      </section>

      {busy && <progress className={styles.progress} aria-label="Upload progress" value={progress} max={100} />}

      <div className={styles.includes}>
        <div>
          <b id="intake-includes">This profile will include</b>
          <ul aria-labelledby="intake-includes" data-testid="profile-includes">
            {profileIncludes(Boolean(pdf)).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
        <div className={styles.go}>
          <button type="submit" className={`primary ${styles.analyse}`} disabled={busy}>
            {busy ? "Uploading..." : "Analyse talk"}
            {!busy && <Icon name="arrow-right" size={16} />}
          </button>
        </div>
      </div>
    </form>
  );
}
