"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type DragEvent, type PointerEvent } from "react";
import { BernyFigure, BernyPeek, DropWave } from "../components/berny/Berny";
import Icon from "../components/icons/Icon";
import { summarize, type ProfileEvent } from "../components/profile/summarize";
import sample from "../components/profile/fixtures/real1-report.json";
import { clearPendingUpload, setPendingUpload } from "../lib/pendingUpload";
import { VIDEO_TYPES_LABEL } from "./intake/infer";
import { splitHeadline } from "./report/tiles";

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

/** Short lines Berny cycles through: how the app works, never praise, scores or coaching tips. */
const BERNY_NOTES = [
  "I measure on this computer, and by default your recording is deleted after measuring.",
  "I describe what happened. I never give an overall score.",
  "Every measurement shows how strong the research behind it is.",
  "Got slides? You can add a PDF on the next step.",
  "Metrics only mode keeps the AI and filler services out of it.",
];
const DRAG_NOTE = "Drop it here and I'll take a look.";
const NOTE_EVERY_MS = 7000;

const SAMPLE_EVENTS = sample.events as unknown as ProfileEvent[];

/** Three headline figures from the bundled sample profile (computed, not typed in). */
function sampleStats(): { value: string; unit: string }[] {
  const sums = summarize(SAMPLE_EVENTS);
  const pick = (metric: string, unit: string) => {
    const s = sums.find((x) => x.metric === metric);
    return s ? { value: splitHeadline(s.headline).value, unit } : null;
  };
  return [pick("S1", "wpm"), pick("S2", "pauses"), pick("S3", "fillers")].filter(
    (x): x is { value: string; unit: string } => x !== null,
  );
}

/** A small, label-free strip of the sample talk: pace windows, gesture energy, pauses. */
function SampleStrip() {
  const dur = Math.max(...SAMPLE_EVENTS.map((e) => e.t_end ?? e.t_start)) || 1;
  const pct = (t: number) => `${(t / dur) * 100}%`;
  const of = (m: string) => SAMPLE_EVENTS.filter((e) => e.metric === m);
  const num = (e: ProfileEvent, k: string) => Number((e.value as Record<string, unknown>)[k] ?? 0);
  const b1 = of("B1");
  const maxB1 = Math.max(...b1.map((e) => num(e, "energy")), 1e-9);
  return (
    <span className="d-mini-strip" aria-hidden="true">
      <span className="d-mini-lane">
        {of("S1").map((e) => (
          <i
            key={e.id}
            className="bar"
            style={{ left: pct(e.t_start), width: pct((e.t_end ?? e.t_start) - e.t_start), height: `${Math.min(100, (num(e, "wpm") / 140) * 100)}%` }}
          />
        ))}
      </span>
      <span className="d-mini-lane">
        {b1.map((e) => (
          <i
            key={e.id}
            className="bar exp"
            style={{ left: pct(e.t_start), width: `calc(${pct((e.t_end ?? e.t_start) - e.t_start)} - 1px)`, height: `${(num(e, "energy") / maxB1) * 100}%` }}
          />
        ))}
      </span>
      <span className="d-mini-lane">
        {of("S2").map((e) => (
          <i key={e.id} className="span" style={{ left: pct(e.t_start), width: pct((e.t_end ?? e.t_start) - e.t_start) }} />
        ))}
      </span>
    </span>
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

const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export default function Home() {
  const router = useRouter();
  const [reports, setReports] = useState<PastReport[] | null>(null);
  const [privacy, setPrivacy] = useState<Privacy | null>(null);
  const [note, setNote] = useState(0);
  const [noteOut, setNoteOut] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [ear, setEar] = useState(0);
  const heroRef = useRef<HTMLDivElement>(null);
  const lookRaf = useRef(0);

  // Back on Home means an earlier drop was not carried through consent: forget it.
  useEffect(() => clearPendingUpload(), []);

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

  // Next note with a short fade (instant under reduced motion).
  const nextNote = useCallback(() => {
    if (reducedMotion()) {
      setNote((n) => (n + 1) % BERNY_NOTES.length);
      return;
    }
    setNoteOut(true);
    setTimeout(() => {
      setNote((n) => (n + 1) % BERNY_NOTES.length);
      setNoteOut(false);
    }, 180);
  }, []);

  // Rotate the note while Home is open; paused on hover, while dragging, or when the tab is hidden.
  useEffect(() => {
    const t = setInterval(() => {
      const hero = heroRef.current;
      if (!hero || hero.matches(":hover") || dragging || document.hidden || reducedMotion()) return;
      nextNote();
    }, NOTE_EVERY_MS);
    return () => clearInterval(t);
  }, [dragging, nextNote]);

  // Berny's eyes follow the pointer (at most 3 px).
  function onPointerMove(e: PointerEvent<HTMLElement>) {
    if (lookRaf.current || dragging || reducedMotion()) return;
    const x = e.clientX;
    const y = e.clientY;
    lookRaf.current = requestAnimationFrame(() => {
      lookRaf.current = 0;
      const fig = heroRef.current?.querySelector<SVGSVGElement>(".b-fig");
      const look = heroRef.current?.querySelector<SVGGElement>(".b-look");
      if (!fig || !look) return;
      const r = fig.getBoundingClientRect();
      const dx = x - (r.left + r.width * 0.5);
      const dy = y - (r.top + r.height * 0.45);
      const d = Math.hypot(dx, dy) || 1;
      const k = Math.min(3, d / 40) / d;
      look.style.transform = `translate(${dx * k}px, ${dy * k}px)`;
    });
  }

  function setDrag(on: boolean) {
    setDragging(on);
    const look = heroRef.current?.querySelector<SVGGElement>(".b-look");
    if (look) look.style.transform = on ? "translate(1px, 3px)" : "";
  }

  // A recording dropped here is carried to the upload form after the consent step.
  function onDrop(ev: DragEvent<HTMLAnchorElement>) {
    ev.preventDefault();
    setDrag(false);
    const file = Array.from(ev.dataTransfer.files).find((f) => !/\.pdf$/i.test(f.name)) ?? null;
    if (file) setPendingUpload(file);
    router.push("/consent/");
  }

  return (
    <main className="wide d-start" onPointerMove={onPointerMove}>
      <header className="d-start-head">
        <div
          ref={heroRef}
          key={ear}
          className={`b-hero${dragging ? " drag" : ""}${ear ? " ear" : ""}`}
        >
          <button
            className="b-btn"
            type="button"
            aria-label="Show another note from Berny"
            onClick={() => {
              nextNote();
              setEar((n) => n + 1);
            }}
          >
            <BernyFigure />
          </button>
          <div className="b-bubble">
            <h1>Ready when you are! Let&apos;s see your talk.</h1>
            <p className="b-sub">
              I&apos;ll give you an in-depth look at your practice run: every pause, filler word and
              pace change, placed where it happened, with the research behind it. What to do next is
              your call.
            </p>
            <p className={`b-note${noteOut ? " out" : ""}`} aria-live="polite">
              {dragging ? DRAG_NOTE : BERNY_NOTES[note]}
            </p>
          </div>
        </div>
      </header>

      <div className="d-start-grid">
        <Link
          href="/consent/"
          className={`d-drop${dragging ? " dragging" : ""}`}
          aria-describedby="drop-help"
          onDragEnter={() => setDrag(true)}
          onDragOver={(e) => {
            e.preventDefault();
            if (!dragging) setDrag(true);
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrag(false);
          }}
          onDrop={onDrop}
        >
          <DropWave />
          <span className="d-drop-ico">
            <Icon name="cloud-upload" size={32} />
          </span>
          <b>Drop a practice recording here</b>
          <span id="drop-help" className="muted">
            or choose a file · {VIDEO_TYPES_LABEL}
          </span>
          <span className="d-peek">
            <BernyPeek />
            <span className="btn primary">
              <Icon name="upload" size={16} />
              Choose a recording
            </span>
          </span>
          <ol className="d-how" aria-label="What happens next">
            <li>
              <Icon name="shield-check" size={16} />
              <span>Consent</span>
            </li>
            <li>
              <Icon name="gauge" size={16} />
              <span>Measured locally</span>
            </li>
            <li>
              <Icon name="chart-line" size={16} />
              <span>Read the profile</span>
            </li>
          </ol>
        </Link>

        <div className="d-side">
          <section className="d-card d-card-sample" aria-labelledby="sample-h">
            <h2 id="sample-h">
              <Icon name="book-open" size={16} /> New here?
            </h2>
            <Link href="/report/?sample=1" className="d-mini" aria-label="Open the sample profile">
              <span className="d-mini-tag">Sample · not a real result</span>
              <span className="d-mini-stats">
                {sampleStats().map((st) => (
                  <span key={st.unit}>
                    <b>{st.value}</b> {st.unit}
                  </span>
                ))}
              </span>
              <SampleStrip />
            </Link>
            <p className="muted">
              See what you get back: a timeline, measurements with their evidence labels, and AI
              notes (AI-written, unvalidated) kept apart.
            </p>
            <Link href="/report/?sample=1" className="btn">
              Open the sample profile <Icon name="arrow-right" size={16} />
            </Link>
          </section>

          {reports !== null && reports.length > 0 && (
            <section className="d-card" aria-labelledby="reports-h">
              <h2 id="reports-h">
                <Icon name="chart-line" size={16} /> Your profiles
              </h2>
              <ul className="d-reports">
                {reports.map((r) => (
                  <li key={r.id}>
                    <Link href={`/report/?session=${r.id}`}>{r.label}</Link>
                  </li>
                ))}
              </ul>
              <p className="muted">
                These stay only until you close the app. To keep a copy, use Save as PDF or Download
                JSON on the report page.
              </p>
            </section>
          )}

          <section className="d-card" aria-labelledby="privacy-h">
            <h2 id="privacy-h">
              <Icon name="shield-check" size={16} /> Privacy
            </h2>
            <ul className="d-facts">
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
            <Link href="/settings/" className="d-link">
              <Icon name="settings" size={14} /> Change in Settings
            </Link>
          </section>
        </div>
      </div>

      <p className="d-reassure">A practice profile describes what happened. There is no overall score.</p>
    </main>
  );
}
