"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import styles from "./home.module.css";

interface PastReport {
  id: string;
  label: string;
}

const TALK_LABELS: Record<string, string> = { deck: "Talk with slides", voice_only: "Talk without slides" };

async function loadPastReports(): Promise<PastReport[]> {
  const r = await fetch("/api/sessions");
  if (!r.ok) return [];
  const ids: string[] = ((await r.json()) as { sessions?: string[] }).sessions ?? [];
  const out = await Promise.all(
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
  return out;
}

export default function Home() {
  const [reports, setReports] = useState<PastReport[] | null>(null);

  useEffect(() => {
    let live = true;
    loadPastReports()
      .then((r) => live && setReports(r))
      .catch(() => live && setReports([]));
    return () => {
      live = false;
    };
  }, []);

  return (
    <main>
      <section className={styles.hero}>
        <h1>Practise your talk, see what happened</h1>
        <p className="muted">
          Upload a recording of your presentation. You get a practice profile: pace, pauses, filler
          words, gestures and slide timing, each with how strong the evidence is. There is no overall
          score, and the video stays on this computer.
        </p>
        <Link href="/consent/" className={styles.start}>
          Start a practice talk
        </Link>
      </section>

      <ol className={styles.steps} aria-label="How it works">
        <li>
          <b>1. Record</b>
          <span>Film yourself presenting, 2 to 5 minutes, with your phone or webcam.</span>
        </li>
        <li>
          <b>2. Upload</b>
          <span>Add the video. Add your slides as a PDF if you used any.</span>
        </li>
        <li>
          <b>3. Read your profile</b>
          <span>Wait a few minutes, then explore the timeline and cards. Save it as a PDF.</span>
        </li>
      </ol>

      <section className={`card ${styles.tips}`}>
        <h2>For the best results</h2>
        <ul>
          <li>Frame yourself from the waist up so your hands are visible.</li>
          <li>Face the camera and speak in a quiet room.</li>
          <li>Export your slides to PDF (PowerPoint or Google Slides: File, then Download as PDF).</li>
        </ul>
      </section>

      <section className={styles.past}>
        <h2>Your reports</h2>
        {reports === null && <p className="muted">Loading…</p>}
        {reports !== null && reports.length === 0 && (
          <p className="muted">No reports yet. Start a practice talk above.</p>
        )}
        {reports !== null && reports.length > 0 && (
          <ul>
            {reports.map((r) => (
              <li key={r.id}>
                <Link href={`/report/?session=${r.id}`}>{r.label}</Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="muted">
        AI-written notes are optional. Turn them on or off in <Link href="/settings/">Settings</Link>.
      </p>
    </main>
  );
}
