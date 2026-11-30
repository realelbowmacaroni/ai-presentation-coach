import type { SessionEvent } from "../../lib/api";

/** The subset of a section 4.3 event the profile cards read. */
export type ProfileEvent = Pick<
  SessionEvent,
  "id" | "metric" | "t_start" | "t_end" | "value" | "evidence_tier" | "measurement_status" | "display" | "caveat_key"
>;

export interface Summary {
  metric: string;
  title: string;
  headline: string;
  text: string;
  tier: ProfileEvent["evidence_tier"];
  status: ProfileEvent["measurement_status"];
  display: ProfileEvent["display"];
  caveatKey: string | null;
}

/** Card order, as in the prototype report. */
export const METRIC_ORDER = ["S1", "S2", "S4", "D1", "S3", "B1", "D2"];

export const METRIC_TITLES: Record<string, string> = {
  S1: "Speaking pace",
  S2: "Pause profile",
  S3: "Filler words",
  S4: "Pitch variation",
  B1: "Gesture activity",
  D1: "Slide text density",
  D2: "Slide reading overlap",
};

export function fmtTime(t: number): string {
  const s = Math.max(0, Math.round(t));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const round = (n: number, dp = 1) => Math.round(n * 10 ** dp) / 10 ** dp;
const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;
const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

function nums(evs: ProfileEvent[], key: string): number[] {
  return evs
    .map((e) => e.value?.[key])
    .filter((v): v is number => typeof v === "number" && Number.isFinite(v));
}

function describe(metric: string, all: ProfileEvent[], durationS?: number): { headline: string; text: string } {
  // Whole-talk summary rows describe the metric; per-window counts use the timed events only.
  const timed = all.filter((e) => e.value?.kind !== "summary");
  const evs = timed.length ? timed : all;
  const min = durationS && durationS > 0 ? durationS / 60 : null;
  if (metric === "S1") {
    const w = nums(evs, "wpm");
    if (w.length) {
      const lo = evs.find((e) => e.value?.wpm === Math.min(...w))!;
      const hi = evs.find((e) => e.value?.wpm === Math.max(...w))!;
      const avg = `Your pace averaged ${round(mean(w))} words per minute`;
      return {
        headline: `${round(mean(w))} words per minute (mean)`,
        text:
          w.length === 1
            ? `${avg}; the talk was too short to compare parts of it.`
            : `${avg} across ${plural(w.length, "window")}. ` +
              `Slowest window: ${Math.min(...w)} at ${fmtTime(lo.t_start)}; fastest: ${Math.max(...w)} at ${fmtTime(hi.t_start)}.`,
      };
    }
  }
  if (metric === "S2") {
    const p = nums(evs, "pause_s");
    const total = p.reduce((a, b) => a + b, 0);
    const rate = min ? ` (${round(p.length / min)} per minute)` : "";
    return {
      headline: plural(p.length, "pause"),
      text: p.length
        ? `${plural(p.length, "pause")} ${p.length === 1 ? "was" : "were"} detected${rate}; the longest lasted ${round(Math.max(...p), 2)} s and together they added up to ${round(total, 1)} s.`
        : "No pauses were detected.",
    };
  }
  if (metric === "S3") {
    const by: Record<string, number> = {};
    for (const e of evs) {
      const w = typeof e.value?.word === "string" ? e.value.word : "filler";
      by[w] = (by[w] ?? 0) + 1;
    }
    const parts = Object.entries(by).map(([w, n]) => `${w}: ${n}`).join(", ");
    const rate = min ? ` (${round(evs.length / min, 2)} per minute)` : "";
    return {
      headline: `${plural(evs.length, "filler word")}${min ? `, ${round(evs.length / min, 2)} per minute` : ""}`,
      text: `${plural(evs.length, "filler word")} ${evs.length === 1 ? "was" : "were"} counted${rate}. By word, ${parts}.`,
    };
  }
  if (metric === "B1") {
    const e = nums(evs, "energy");
    if (e.length) {
      return {
        headline: `mean energy ${round(mean(e), 2)}`,
        text:
          `Hand and arm movement energy (relative to shoulder width) averaged ${round(mean(e), 2)} ` +
          `across ${plural(e.length, "five-second bin")}, peaking at ${round(Math.max(...e), 2)}.`,
      };
    }
  }
  if (metric === "S4") {
    const s = nums(evs, "sd_semitones");
    if (s.length) {
      return {
        headline: `SD ${round(mean(s), 2)} semitones`,
        text: `Pitch varied with a standard deviation of about ${round(mean(s), 2)} semitones around your own median, across ${plural(s.length, "window")}.`,
      };
    }
  }
  return {
    headline: `${evs.length} events`,
    text: `${evs.length} timed ${evs.length === 1 ? "event was" : "events were"} reported for this measurement.`,
  };
}

/** One summary per metric present in the events, derived client-side. */
export function summarize(events: ProfileEvent[], durationS?: number): Summary[] {
  const by = new Map<string, ProfileEvent[]>();
  for (const e of events) {
    if (e.measurement_status === ("M3" as string)) continue;
    by.set(e.metric, [...(by.get(e.metric) ?? []), e]);
  }
  const ids = [
    ...METRIC_ORDER.filter((m) => by.has(m)),
    ...[...by.keys()].filter((m) => !METRIC_ORDER.includes(m)).sort(),
  ];
  return ids.map((metric) => {
    const evs = by.get(metric)!;
    const first = evs[0];
    return {
      metric,
      title: METRIC_TITLES[metric] ?? metric,
      ...describe(metric, evs, durationS),
      tier: first.evidence_tier,
      status: first.measurement_status,
      display: first.display,
      caveatKey: first.caveat_key,
    };
  });
}
