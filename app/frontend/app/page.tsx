"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { STATUS_HELP, TIER_HELP } from "../components/profile/ProfileCard";
import styles from "./home.module.css";

interface PastReport {
  id: string;
  label: string;
}

interface Privacy {
  metricsOnly: boolean;
  keepMedia: boolean;
}

const TALK_LABELS: Record<string, string> = {
  deck: "Talk with slides",
  voice_only: "Talk without slides",
};

async function loadPastReports(): Promise<PastReport[]> {
  const r = await fetch("/api/sessions");
  if (!r.ok) return [];
  const ids: string[] = ((await r.json()) as { sessions?: string[] }).sessions ?? [];
  return Promise.all(
    ids.map(async (id, i) => {
      let label = `Practice talk ${i + 1}`;
      try {
        const j = await fetch(`/api/session/${id}/json`);
        if (j.ok) {
          const t = ((await j.json()) as { talk_type?: string }).talk_type;
          if (t && TALK_LABELS[t]) label = `${TALK_LABELS[t]} (${i + 1})`;
        }
      } catch {
        /* keep the plain label */
      }
      return { id, label };
    }),
  );
}

async function loadPrivacy(): Promise<Privacy | null> {
  const r = await fetch("/api/settings");
  if (!r.ok) return null;
  const s = (await r.json()) as { metrics_only?: boolean; keep_media_default?: boolean };
  return { metricsOnly: Boolean(s.metrics_only), keepMedia: Boolean(s.keep_media_default) };
}

export default function Home() {
  const [reports, setReports] = useState<PastReport[] | null>(null);
  const [privacy, setPrivacy] = useState<Privacy | null>(null);

  useEffect(() => {
    let live = true;
    loadPastReports()
      .then((r) => live && setReports(r))
      .catch(() => live && setReports([]));
    loadPrivacy()
      .then((p) => live && setPrivacy(p))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  return (
    <main className={styles.wrap}>
      <header className={styles.head}>
        <span className="berny-logo" style={{ "--s": "64px" } as React.CSSProperties} aria-hidden="true" />
        <div>
          <h1>Hi, I&apos;m Berny. Show me your talk.</h1>
          <p className="muted">
            Upload a recording and I&apos;ll describe what happened, moment by moment.
          </p>
        </div>
      </header>

      <div className={styles.grid}>
        <Link href="/consent/" className={styles.drop}>
          <span className={styles.dropIcon} aria-hidden="true">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 13v8" />
              <path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2" />
              <path d="m8 17 4-4 4 4" />
            </svg>
          </span>
          <b>Upload a practice recording</b>
          <span className="muted">MP4, MOV, MKV, WEBM, M4A or WAV · slides as PDF are optional</span>
          <span className={styles.dropButton}>Start a practice talk</span>
          <ol className={styles.how} aria-label="What happens next">
            <li>1 · Consent</li>
            <li>2 · Measured on this computer</li>
            <li>3 · Read the profile</li>
          </ol>
        </Link>

        <div className={styles.side}>
          <section className={`${styles.card} ${styles.sunk}`} aria-labelledby="reports-h">
            <h2 id="reports-h">Your profiles</h2>
            {reports === null && <p className="muted">Loading…</p>}
            {reports !== null && reports.length === 0 && (
              <p className="muted">
                No profiles from this session yet. Profiles stay only until you close the app. You
                get a timeline, measurements with their evidence labels, and AI notes kept apart.
              </p>
            )}
            {reports !== null && reports.length > 0 && (
              <>
                <ul className={styles.reports}>
                  {reports.map((r) => (
                    <li key={r.id}>
                      <Link href={`/report/?session=${r.id}`}>{r.label}</Link>
                    </li>
                  ))}
                </ul>
                <p className={`muted ${styles.reportsNote}`}>
                  These stay only until you close the app. To keep a copy, use Save as PDF or
                  Download JSON on the report page.
                </p>
              </>
            )}
          </section>

          <section className={styles.card} aria-labelledby="privacy-h">
            <h2 id="privacy-h">Privacy</h2>
            <ul className={styles.facts}>
              <li>
                <span>Measuring</span>
                <b>On this computer</b>
              </li>
              <li>
                <span>Recording</span>
                <b>{privacy?.keepMedia ? "Kept on this computer" : "Deleted after measuring"}</b>
              </li>
              <li>
                <span>Metrics-only mode</span>
                <b>{privacy ? (privacy.metricsOnly ? "On" : "Off") : "…"}</b>
              </li>
            </ul>
            <Link href="/settings/">Change in Settings</Link>
          </section>

          <section className={styles.card} aria-labelledby="tips-h">
            <h2 id="tips-h">For the best results</h2>
            <ul className={styles.tips}>
              <li>Frame yourself from the waist up so your hands are visible.</li>
              <li>Face the camera and speak in a quiet room.</li>
              <li>Export slides to PDF (File, then Download as PDF).</li>
            </ul>
          </section>
        </div>
      </div>

      <section className={`${styles.card} ${styles.badges}`} aria-labelledby="badges-h">
        <h2 id="badges-h">Badges in your report</h2>
        <p>
          Each measurement shows its research evidence tier (E1 to E4) and its local measurement
          status. Every measurement in this version has status M2. Hover a badge for its meaning.
        </p>
        <ul className={styles.labels}>
          {["E1", "E2", "E3", "E4"].map((tier) => (
            <li key={tier}>{TIER_HELP[tier]}</li>
          ))}
          <li>{STATUS_HELP.M2}</li>
        </ul>
      </section>

      <p className={styles.reassure}>
        A practice profile describes what happened. There is no overall score.
      </p>
    </main>
  );
}
