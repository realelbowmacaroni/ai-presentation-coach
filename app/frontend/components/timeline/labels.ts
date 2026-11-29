import type { SessionEvent } from "../../lib/api";

/** The subset of a section 4.3 event the timeline needs. */
export type TimelineEvent = Pick<SessionEvent, "id" | "metric" | "t_start" | "t_end" | "value"> &
  Partial<Pick<SessionEvent, "display">>;

/** Lane order and names. Unknown metrics get their own lane after these, named by id. */
export const LANES: { metric: string; label: string }[] = [
  { metric: "S1", label: "Pace" },
  { metric: "S4", label: "Pitch" },
  { metric: "B1", label: "Gesture" },
  { metric: "S2", label: "Pauses" },
  { metric: "S3", label: "Fillers" },
];

export function laneLabel(metric: string): string {
  return LANES.find((l) => l.metric === metric)?.label ?? metric;
}

export function fmtTime(t: number): string {
  const s = Math.max(0, Math.round(t));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r < 10 ? "0" : ""}${r}`;
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

/** Plain, descriptive text for an event. No judgement words. */
export function describeEvent(e: TimelineEvent): string {
  const v = e.value ?? {};
  switch (e.metric) {
    case "S1":
      return num(v.wpm) !== null ? `${v.wpm} words per minute` : "pace window";
    case "S2":
      return num(v.pause_s) !== null ? `pause of ${v.pause_s} seconds` : "pause";
    case "S3":
      return typeof v.word === "string" ? `filler word "${v.word}"` : "filler word";
    case "B1":
      return num(v.energy) !== null ? `gesture movement ${v.energy}` : "gesture movement";
    case "S4":
      return "pitch variation window";
    default:
      return "event";
  }
}

export function eventAriaLabel(e: TimelineEvent): string {
  const span =
    e.t_end - e.t_start > 0.5
      ? `${fmtTime(e.t_start)} to ${fmtTime(e.t_end)}`
      : fmtTime(e.t_start);
  return `${laneLabel(e.metric)}, ${span}, ${describeEvent(e)}. Seek to ${fmtTime(e.t_start)}.`;
}

/** A single number to scale bar height by, or null for marker-style events. */
export function magnitude(e: TimelineEvent): number | null {
  if (e.metric === "S1") return num(e.value?.wpm);
  if (e.metric === "B1") return num(e.value?.energy);
  if (e.metric === "S4") {
    return num(e.value?.sd_semitones) ?? num(e.value?.value);
  }
  return null;
}
