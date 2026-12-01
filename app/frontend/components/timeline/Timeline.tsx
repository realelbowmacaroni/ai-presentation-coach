"use client";

import { useMemo } from "react";
import type { MouseEvent } from "react";
import { LANES, eventAriaLabel, fmtTime, laneLabel, magnitude } from "./labels";
import type { TimelineEvent } from "./labels";
import styles from "./timeline.module.css";
import type { Legend } from "../../app/report/payload";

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
  /** Plain names, units and "Not measured" copy from the config; without it rows use short built-in labels. */
  legend?: Legend | null;
}

const MIN_WIDTH_PCT = 0.4;
/** Per-slide deck measurements: shown on the deck card; the "Slides" lane (D3) shows timing. */
const NOT_TIMED = new Set(["D1", "D1a", "D1b", "D1c", "D2", "B2"]);

/** Metrics whose rows plot a value; an event without that value is not measured and is not drawn. */
const VALUE_METRICS = new Set(["S1", "S4", "S5", "B1", "B3", "D3"]);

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
  legend = null,
}: TimelineProps) {
  const lanesCopy = legend?.timeline.lanes ?? {};
  const rowLabel = (metric: string) =>
    lanesCopy[metric]?.label ?? legend?.metric_names[metric] ?? (LANES.some((l) => l.metric === metric) ? laneLabel(metric) : (legend?.unnamed_measure ?? laneLabel(metric)));
  const notMeasuredText = legend?.not_measured ?? "Not measured";
  const unitOf = (metric: string) => lanesCopy[metric]?.unit_short;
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
      const all = by.get(metric) ?? [];
      // An event with no value for a value row was not measured: draw nothing for it.
      const list = VALUE_METRICS.has(metric) ? all.filter((e) => magnitude(e) !== null) : all;
      const mags = list.map(magnitude).filter((m): m is number => m !== null);
      const isWindow = metric !== "D3" && list.length > 1 && list.every((e) => e.value?.kind === "window");
      const unmeasured = VALUE_METRICS.has(metric) && list.length === 0;
      return { metric, list, lo: Math.min(...mags), hi: Math.max(...mags), isWindow, unmeasured };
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

  if (lanes.length === 0 && notes.length === 0) {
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
          <span className={styles.label}>
            {lanesCopy.notes?.label ?? "Notes"}
            {unitOf("notes") && <small className={styles.unit}>{unitOf("notes")}</small>}
          </span>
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
      {lanes.map(({ metric, list, lo, hi, isWindow, unmeasured }) => (
        <div key={metric} className={styles.lane} data-testid={`lane-${metric}`}>
          <span className={styles.label}>
            {rowLabel(metric)}
            {unitOf(metric) && <small className={styles.unit}>{unitOf(metric)}</small>}
          </span>
          <div className={styles.track} onClick={seekFromTrack}>
            {unmeasured && (
              <span className={styles.notMeasured} data-testid={`not-measured-${metric}`}>
                {notMeasuredText}
              </span>
            )}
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
              list.map((e) => {
                const aria = eventAriaLabel(e, rowLabel(e.metric));
                return (
                  <button
                    key={e.id}
                    type="button"
                    className={styles.dot}
                    style={{ left: `${pct((e.t_start + e.t_end) / 2, dur)}%` }}
                    aria-label={aria}
                    title={aria}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      onSeek(e.t_start);
                    }}
                  />
                );
              })}
            {!isWindow && list.map((e) => {
              const m = magnitude(e);
              const h = m === null ? 100 : hi > lo ? 30 + ((m - lo) / (hi - lo)) * 70 : 70;
              const left = pct(e.t_start, dur);
              const width = Math.max(MIN_WIDTH_PCT, pct(e.t_end, dur) - left);
              const aria = eventAriaLabel(e, rowLabel(e.metric));
              return (
                <button
                  key={e.id}
                  type="button"
                  className={`${styles.event} ${KIND_CLASS[e.metric] ? styles[KIND_CLASS[e.metric]] : ""} ${e.display === "experimental" ? styles.experimental : ""}`}
                  style={{ left: `${left}%`, width: `${width}%`, height: `${h}%` }}
                  aria-label={aria}
                  title={aria}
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
      <div className={styles.axis}>
        <span className={styles.label} data-testid="time-axis-label" title={legend?.timeline.time_axis.label}>
          {legend?.timeline.time_axis.label ? <small className={styles.unit}>{legend.timeline.time_axis.unit}</small> : null}
        </span>
        <div className={styles.ticks} aria-hidden="true">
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
