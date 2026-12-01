"use client";

import { useMemo } from "react";
import type { MouseEvent } from "react";
import { LANES, eventAriaLabel, fmtTime, laneLabel, magnitude } from "./labels";
import type { TimelineEvent } from "./labels";
import styles from "./timeline.module.css";

export interface TimelineProps {
  events: TimelineEvent[];
  /** Total length in seconds; events are positioned as a fraction of this. */
  durationS: number;
  /** Called with a time in seconds when an event or the track is activated. */
  onSeek: (t: number) => void;
  /** Optional playhead position in seconds. */
  currentTime?: number;
  /** AI notes shown as numbered markers in a "Notes" lane above the measurements. */
  notes?: { t: number; label: string }[];
  /**
   * Goal/rubric checklist claims (G-CHK overlay): one marker per claim timestamp, numbered by
   * checklist item so it matches the list under Measurements. `label` is the item and its result.
   */
  checklist?: { t: number; n: number; label: string; met: boolean }[];
}

const MIN_WIDTH_PCT = 0.4;
/** Per-slide deck measurements: shown on the deck card; the "Slides" lane (D3) shows timing. */
const NOT_TIMED = new Set(["D1", "D1b", "D2", "B2"]);

/** Pauses draw as spans across the lane, filler words as thin dashed ticks; the rest as bars. */
const KIND_CLASS: Record<string, string> = { S2: "span", S3: "tick" };

function pct(t: number, dur: number): number {
  return Math.max(0, Math.min(100, (t / dur) * 100));
}

export default function Timeline({
  events,
  durationS,
  onSeek,
  currentTime,
  notes = [],
  checklist = [],
}: TimelineProps) {
  const dur = durationS > 0 ? durationS : 1;

  const lanes = useMemo(() => {
    const by = new Map<string, TimelineEvent[]>();
    for (const e of events) {
      if (e.value?.kind === "summary") continue; // whole-talk summaries belong on the cards, not the timeline
      if (NOT_TIMED.has(e.metric)) continue; // per-slide deck metrics live on the deck card
      const list = by.get(e.metric) ?? [];
      list.push(e);
      by.set(e.metric, list);
    }
    const known = LANES.map((l) => l.metric).filter((m) => by.has(m));
    const other = [...by.keys()].filter((m) => !LANES.some((l) => l.metric === m)).sort();
    return [...known, ...other].map((metric) => {
      const list = by.get(metric) ?? [];
      const mags = list.map(magnitude).filter((m): m is number => m !== null);
      const isWindow = metric !== "D3" && list.length > 1 && list.every((e) => e.value?.kind === "window");
      return { metric, list, lo: Math.min(...mags), hi: Math.max(...mags), isWindow };
    });
  }, [events]);

  const ticks = useMemo(() => {
    const step = dur > 600 ? 120 : dur > 180 ? 60 : 30;
    const out: number[] = [];
    for (let t = 0; t <= dur; t += step) out.push(t);
    return out;
  }, [dur]);

  function seekFromTrack(ev: MouseEvent<HTMLDivElement>) {
    const rect = ev.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const frac = (ev.clientX - rect.left) / rect.width;
    onSeek(Math.max(0, Math.min(dur, frac * dur)));
  }

  if (events.length === 0) {
    return (
      <p className="muted" data-testid="timeline-empty">
        No timed events to show on the timeline.
      </p>
    );
  }

  return (
    <div className={styles.timeline} role="group" aria-label="Timeline of timed events">
      {notes.length > 0 && (
        <div className={styles.lane} data-testid="lane-notes">
          <span className={styles.label}>Notes</span>
          <div className={`${styles.track} ${styles.notesTrack}`} onClick={seekFromTrack}>
            {notes.map((n, i) => (
              <button
                key={`${n.t}-${i}`}
                type="button"
                className={styles.note}
                style={{ left: `${pct(n.t, dur)}%` }}
                aria-label={`Note ${i + 1}, ${n.label}, at ${fmtTime(n.t)}. Seek to ${fmtTime(n.t)}.`}
                title={`${n.label} · ${fmtTime(n.t)}`}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSeek(n.t);
                }}
              >
                {i + 1}
              </button>
            ))}
            {currentTime !== undefined && (
              <span className={styles.cursor} style={{ left: `${pct(currentTime, dur)}%` }} aria-hidden="true" />
            )}
          </div>
        </div>
      )}
      {checklist.length > 0 && (
        <div className={styles.lane} data-testid="lane-checklist">
          <span className={styles.label}>Checklist</span>
          <div className={`${styles.track} ${styles.notesTrack}`} onClick={seekFromTrack}>
            {checklist.map((c, i) => (
              <button
                key={`${c.n}-${c.t}-${i}`}
                type="button"
                className={`${styles.note} ${styles.check} ${c.met ? "" : styles.checkOpen}`}
                style={{ left: `${pct(c.t, dur)}%` }}
                aria-label={`Checklist item ${c.n}, ${c.label}, at ${fmtTime(c.t)}. Seek to ${fmtTime(c.t)}.`}
                title={`${c.n}. ${c.label} · ${fmtTime(c.t)}`}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSeek(c.t);
                }}
              >
                {c.n}
              </button>
            ))}
            {currentTime !== undefined && (
              <span className={styles.cursor} style={{ left: `${pct(currentTime, dur)}%` }} aria-hidden="true" />
            )}
          </div>
        </div>
      )}
      {lanes.map(({ metric, list, lo, hi, isWindow }) => (
        <div key={metric} className={styles.lane} data-testid={`lane-${metric}`}>
          <span className={styles.label}>{laneLabel(metric)}</span>
          <div className={styles.track} onClick={seekFromTrack}>
            {isWindow && (
              <svg className={styles.line} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                <polyline
                  fill="none"
                  vectorEffect="non-scaling-stroke"
                  points={list
                    .map((e) => {
                      const m = magnitude(e);
                      const y = m === null || hi <= lo ? 50 : 90 - ((m - lo) / (hi - lo)) * 80;
                      return `${pct((e.t_start + e.t_end) / 2, dur)},${y}`;
                    })
                    .join(" ")}
                />
              </svg>
            )}
            {isWindow &&
              list.map((e) => (
                <button
                  key={e.id}
                  type="button"
                  className={styles.dot}
                  style={{ left: `${pct((e.t_start + e.t_end) / 2, dur)}%` }}
                  aria-label={eventAriaLabel(e)}
                  title={eventAriaLabel(e)}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onSeek(e.t_start);
                  }}
                />
              ))}
            {!isWindow && list.map((e) => {
              const m = magnitude(e);
              const h = m === null ? 100 : hi > lo ? 30 + ((m - lo) / (hi - lo)) * 70 : 70;
              const left = pct(e.t_start, dur);
              const width = Math.max(MIN_WIDTH_PCT, pct(e.t_end, dur) - left);
              return (
                <button
                  key={e.id}
                  type="button"
                  className={`${styles.event} ${KIND_CLASS[e.metric] ? styles[KIND_CLASS[e.metric]] : ""} ${e.display === "experimental" ? styles.experimental : ""}`}
                  style={{ left: `${left}%`, width: `${width}%`, height: `${h}%` }}
                  aria-label={eventAriaLabel(e)}
                  title={eventAriaLabel(e)}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onSeek(e.t_start);
                  }}
                />
              );
            })}
            {currentTime !== undefined && (
              <span
                className={styles.cursor}
                style={{ left: `${pct(currentTime, dur)}%` }}
                aria-hidden="true"
              />
            )}
          </div>
        </div>
      ))}
      <div className={styles.axis} aria-hidden="true">
        <span className={styles.label} />
        <div className={styles.ticks}>
          {ticks.map((t) => (
            <span key={t} style={{ left: `${pct(t, dur)}%` }}>
              {fmtTime(t)}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
