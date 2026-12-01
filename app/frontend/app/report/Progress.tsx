"use client";

import Link from "next/link";
import type { SessionStatus } from "../../lib/api";
import { jobErrorMessage } from "./errors";
import styles from "./report.module.css";

/* Plain-language names for the pipeline stages reported by /api/session/{id}/status. */
const STAGES: { key: string; label: string }[] = [
  { key: "demux", label: "Reading the video" },
  { key: "transcribe", label: "Writing down what you said" },
  { key: "pace_pauses", label: "Measuring pace and pauses" },
  { key: "pitch", label: "Measuring pitch and loudness" },
  { key: "gesture", label: "Looking at gestures and facing" },
  { key: "slides", label: "Matching your slides" },
  { key: "gating", label: "Checking what can be reported" },
  { key: "llm", label: "Writing AI notes" },
  { key: "store", label: "Saving your profile" },
];

export function stageIndex(stage: string | null): number {
  if (!stage) return -1;
  return STAGES.findIndex((s) => s.key === stage);
}

export default function Progress({ status }: { status: SessionStatus | null }) {
  const queued = !status || status.status === "queued";
  const pct = Math.round(Math.max(0, Math.min(1, status?.progress ?? 0)) * 100);
  const current = stageIndex(status?.stage ?? null);

  if (status?.status === "error") {
    return (
      <section className={styles.progress} role="alert">
        <h1>This talk could not be analysed</h1>
        <p>{jobErrorMessage(status.error)}</p>
        <Link href="/consent/" className="pill">
          Try another upload
        </Link>
      </section>
    );
  }

  return (
    <section className={styles.progress} aria-live="polite">
      <span className="berny-logo" style={{ "--s": "56px" } as React.CSSProperties} aria-hidden="true" />
      <h1>Building your practice profile</h1>
      <p className="muted">
        {queued
          ? "Waiting for the previous talk to finish. Yours starts right after."
          : "Everything is measured on this computer. A short talk can still take several minutes."}
      </p>
      <div
        className={styles.bar}
        role="progressbar"
        aria-label="Analysis progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
      >
        <span style={{ width: `${queued ? 0 : Math.max(pct, 3)}%` }} />
      </div>
      <ol className={styles.stages}>
        {STAGES.map((s, i) => (
          <li
            key={s.key}
            data-state={i < current ? "done" : i === current ? "now" : "todo"}
            aria-current={i === current ? "step" : undefined}
          >
            {s.label}
          </li>
        ))}
      </ol>
      {status?.notice && (
        <p role="status" className="note" data-testid="progress-notice">
          {status.notice}
        </p>
      )}
      <p className="muted">You can leave this page open. The profile opens by itself when it is ready.</p>
    </section>
  );
}
