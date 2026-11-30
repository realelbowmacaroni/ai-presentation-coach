"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type DragEvent } from "react";
import { summarize, type ProfileEvent } from "../components/profile/summarize";
import sample from "../components/profile/fixtures/real1-report.json";
import { setPendingUpload } from "../lib/pendingUpload";
import { splitHeadline } from "./report/tiles";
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

/** Short lines Berny cycles through under the greeting. */
const BERNY_NOTES = [
  "I measure on this computer, and your recording is deleted afterwards.",
  "I describe what happened. I never give an overall score.",
  "Every measurement shows how strong the research behind it is.",
  "Got slides? You can add a PDF on the next step.",
  "Metrics only mode keeps the AI and filler services out of it.",
];

/** Three headline figures from the bundled sample profile (computed, not typed in). */
function sampleStats(): { value: string; unit: string }[] {
  const sums = summarize(sample.events as unknown as ProfileEvent[]);
  const pick = (metric: string, unit: string) => {
    const s = sums.find((x) => x.metric === metric);
    return s ? { value: splitHeadline(s.headline).value, unit } : null;
  };
  return [pick("S1", "wpm"), pick("S2", "pauses"), pick("S3", "fillers")].filter(
    (x): x is { value: string; unit: string } => x !== null,
  );
}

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
  const router = useRouter();
  const [reports, setReports] = useState<PastReport[] | null>(null);
  const [privacy, setPrivacy] = useState<Privacy | null>(null);
  const [note, setNote] = useState(0);
  const [dragging, setDragging] = useState(false);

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

  useEffect(() => {
    const t = setInterval(() => setNote((n) => (n + 1) % BERNY_NOTES.length), 6000);
    return () => clearInterval(t);
  }, []);

  // A recording dropped here is carried to the upload form after the consent step.
  function onDrop(ev: DragEvent<HTMLAnchorElement>) {
    ev.preventDefault();
    setDragging(false);
    const file = Array.from(ev.dataTransfer.files).find((f) => !/\.pdf$/i.test(f.name)) ?? null;
    if (file) setPendingUpload(file);
    router.push("/consent/");
  }

  return (
    <main className={styles.wrap}>
      <header className={styles.head}>
        <span className="berny-logo" style={{ "--s": "64px" } as React.CSSProperties} aria-hidden="true" />
        <div>
          <h1>Ready when you are! Let&apos;s see your talk.</h1>
          <p className="muted">
            I&apos;ll give you an in-depth look at your practice run: every pause, filler word and
            pace change, placed where it happened, with the research behind it. What to do next is
            your call.
          </p>
          <p className={styles.note}>{BERNY_NOTES[note]}</p>
        </div>
      </header>

      <div className={styles.grid}>
        <Link
          href="/consent/"
          className={`${styles.drop} ${dragging ? styles.dragging : ""}`}
          aria-describedby="drop-help"
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <span className={styles.dropIcon} aria-hidden="true">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 13v8" />
              <path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2" />
              <path d="m8 17 4-4 4 4" />
            </svg>
          </span>
          <b>Drop a practice recording here</b>
          <span id="drop-help" className="muted">
            or choose a file · MP4, MOV, MKV, WEBM, M4A or WAV
          </span>
          <span className={styles.dropButton}>Choose a recording</span>
          <ol className={styles.how} aria-label="What happens next">
            <li>Consent</li>
            <li>Measured locally</li>
            <li>Read the profile</li>
          </ol>
        </Link>

        <div className={styles.side}>
          <section className={styles.card} aria-labelledby="sample-h">
            <h2 id="sample-h">New here?</h2>
            <Link href="/report/?sample=1" className={styles.mini} aria-label="Open the sample profile">
              <span className={styles.miniTag}>Sample · not a real result</span>
              <span className={styles.miniStats}>
                {sampleStats().map((st) => (
                  <span key={st.unit}>
                    <b>{st.value}</b> {st.unit}
                  </span>
                ))}
              </span>
            </Link>
            <p className="muted">
              See what you get back: a timeline, measurements with their evidence labels, and AI
              notes kept apart.
            </p>
            <Link href="/report/?sample=1" className="pill">
              Open the sample profile
            </Link>
          </section>

          <section className={styles.card} aria-labelledby="reports-h">
            <h2 id="reports-h">Your profiles</h2>
            {reports === null && <p className="muted">Loading…</p>}
            {reports !== null && reports.length === 0 && (
              <p className="muted">
                No profiles from this session yet. Profiles stay only until you close the app.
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
        </div>
      </div>

      <p className={styles.reassure}>
        A practice profile describes what happened. There is no overall score.
      </p>
    </main>
  );
}
