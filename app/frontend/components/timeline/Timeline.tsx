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
}

const MIN_WIDTH_PCT = 0.4;

function pct(t: number, dur: number): number {
  return Math.max(0, Math.min(100, (t / dur) * 100));
}

export default function Timeline({ events, durationS, onSeek, currentTime }: TimelineProps) {
  const dur = durationS > 0 ? durationS : 1;

  const lanes = useMemo(() => {
    const by = new Map<string, TimelineEvent[]>();
    for (const e of events) {
      const list = by.get(e.metric) ?? [];
      list.push(e);
      by.set(e.metric, list);
    }
    const known = LANES.map((l) => l.metric).filter((m) => by.has(m));
    const other = [...by.keys()].filter((m) => !LANES.some((l) => l.metric === m)).sort();
    return [...known, ...other].map((metric) => {
      const list = by.get(metric) ?? [];
      const mags = list.map(magnitude).filter((m): m is number => m !== null);
      return { metric, list, lo: Math.min(...mags), hi: Math.max(...mags) };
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
      {lanes.map(({ metric, list, lo, hi }) => (
        <div key={metric} className={styles.lane} data-testid={`lane-${metric}`}>
          <span className={styles.label}>{laneLabel(metric)}</span>
          <div className={styles.track} onClick={seekFromTrack}>
            {list.map((e) => {
              const m = magnitude(e);
              const h = m === null ? 100 : hi > lo ? 30 + ((m - lo) / (hi - lo)) * 70 : 70;
              const left = pct(e.t_start, dur);
              const width = Math.max(MIN_WIDTH_PCT, pct(e.t_end, dur) - left);
              return (
                <button
                  key={e.id}
                  type="button"
                  className={`${styles.event} ${e.display === "experimental" ? styles.experimental : ""}`}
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
