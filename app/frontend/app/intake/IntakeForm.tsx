"use client";

import { useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import { ApiError, submitIntake } from "../../lib/api";
import type { IntakeRequest, IntakeResponse, Setting } from "../../lib/api";
import CriteriaEditor from "./CriteriaEditor";
import { VISUAL_AIDS, inferTalkType, isMedia, isPdf } from "./infer";
import type { VisualAids } from "./infer";
import styles from "./intake.module.css";

export interface IntakeFormProps {
  submit?: (req: IntakeRequest) => Promise<IntakeResponse>;
  onDone?: (sessionId: string) => void;
  /** Metrics-Only mode (zero third-party egress): the checklist is never drafted. */
  metricsOnly?: boolean;
}

const SETTINGS: { value: Setting; label: string }[] = [
  { value: "class", label: "Class" },
  { value: "pitch", label: "Pitch" },
  { value: "lab", label: "Lab / research" },
  { value: "other", label: "Other" },
];

export function plainError(err: unknown): string {
  if (err instanceof ApiError && err.status === 413) {
    return "That file is too large to upload. Try a shorter or smaller recording.";
  }
  if (err instanceof ApiError && err.status && err.status >= 400 && err.status < 500) {
    return "The upload was not accepted. Check the files and try again.";
  }
  return "Something went wrong while uploading. Nothing was analysed. Please try again.";
}

function defaultSubmit(req: IntakeRequest): Promise<IntakeResponse> {
  return submitIntake(req);
}

export default function IntakeForm({ submit = defaultSubmit, onDone, metricsOnly = false }: IntakeFormProps) {
  const [video, setVideo] = useState<File | null>(null);
  const [pdf, setPdf] = useState<File | null>(null);
  const [aids, setAids] = useState<VisualAids | null>(null);
  const [setting, setSetting] = useState<Setting>("class");
  const [goal, setGoal] = useState("");
  const [approvedCriteria, setApprovedCriteria] = useState<string[] | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const talkType = inferTalkType(pdf);

  function pickVideo(file: File | null) {
    if (file && !isMedia(file)) {
      setError("That does not look like a video or audio file.");
      return;
    }
    setError(null);
    setVideo(file);
  }

  function pickPdf(file: File | null) {
    if (file && !isPdf(file)) {
      setError("The optional deck must be a PDF.");
      return;
    }
    setError(null);
    setPdf(file);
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
        consent: true, // the consent screen precedes this page
        talkType,
        setting,
        deliveryOverride: talkType === "voice_only" ? aids : null,
        goal,
        metricsOnly: metricsOnly || undefined,
        approvedCriteria: metricsOnly ? null : approvedCriteria,
      });
      setProgress(100);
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

      <label
        className={`${styles.drop} ${dragging ? styles.dragging : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <strong>Video file</strong>
        <span className="muted"> (drop it here or choose one)</span>
        <input
          type="file"
          name="video"
          accept="video/*,audio/*,.mp4,.mov,.mkv,.webm,.m4a,.wav"
          onChange={(e) => pickVideo(e.target.files?.[0] ?? null)}
        />
        {video && <span>Selected: {video.name}</span>}
      </label>

      <label className={styles.drop}>
        <strong>Deck as PDF</strong> <span className="muted">(optional)</span>
        <input
          type="file"
          name="pdf"
          accept="application/pdf,.pdf"
          onChange={(e) => pickPdf(e.target.files?.[0] ?? null)}
        />
        {pdf && <span>Selected: {pdf.name}</span>}
      </label>

      <p data-testid="talk-type" className="note">
        {talkType === "deck"
          ? "Deck talk: a PDF is attached, so slide measurements will be included."
          : "No-deck talk: no PDF attached, so slide measurements are skipped."}
      </p>

      {talkType === "voice_only" && (
        <fieldset className={styles.group}>
          <legend>What did you use besides your voice?</legend>
          <div className={styles.options} role="radiogroup" aria-label="Visual aids override">
            {VISUAL_AIDS.map((o) => (
              <label key={o.value} className={styles.option}>
                <input
                  type="radio"
                  name="aids"
                  value={o.value}
                  checked={aids === o.value}
                  onChange={() => setAids(o.value)}
                />
                {o.label}
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <label>
        Setting{" "}
        <select name="setting" value={setting} onChange={(e) => setSetting(e.target.value as Setting)}>
          {SETTINGS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </label>

      <div>
        <label htmlFor="intake-goal">Goal or rubric (optional)</label>
        <textarea
          id="intake-goal"
          name="goal"
          rows={3}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          aria-describedby="intake-goal-hint"
        />
        <p id="intake-goal-hint" className="muted">
          A one-line goal, or paste a rubric. Kept on this computer for now; it is not graded yet.
        </p>
      </div>

      <CriteriaEditor goal={goal} metricsOnly={metricsOnly} onApprovedChange={setApprovedCriteria} />

      {busy && <progress className={styles.progress} aria-label="Upload progress" value={progress} max={100} />}

      <div>
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Uploading..." : "Analyse talk"}
        </button>
      </div>
    </form>
  );
}
