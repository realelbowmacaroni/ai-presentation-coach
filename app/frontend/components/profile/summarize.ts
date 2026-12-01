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
export const METRIC_ORDER = ["S1", "S2", "S4", "S5", "D1", "D3", "S3", "B1", "B3", "B2", "D2", "D1b"];

export const METRIC_TITLES: Record<string, string> = {
  S1: "Speaking pace",
  S2: "Pause profile",
  S3: "Filler words",
  S4: "Pitch variation",
  B1: "Gesture activity",
  D1: "Slide text density",
  D2: "Slide reading overlap",
  S5: "Loudness & audibility",
  B3: "Facing the camera",
  B2: "Illustrative gestures",
  D3: "Time per slide",
  D1b: "Slide layout (headline + visual)",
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

export const NOT_MEASURED = "Not measured";
const notMeasured = (reason: string) => ({ headline: NOT_MEASURED, text: reason });

function describe(metric: string, all: ProfileEvent[], durationS?: number): { headline: string; text: string } {
  const out = describeValues(metric, all, durationS);
  // A missing value is never shown as a dash inside a sentence.
  if (out.headline.includes("–") || out.text.includes("–")) {
    return notMeasured("This value could not be measured for this talk.");
  }
  return out;
}

function describeValues(metric: string, all: ProfileEvent[], durationS?: number): { headline: string; text: string } {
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
  const sum = all.find((e) => e.value?.kind === "summary")?.value ?? {};
  const pct = (v: unknown) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "–");
  if (metric === "S5") {
    if (typeof sum.median_speech_dbfs !== "number") {
      return notMeasured("No speech level could be measured, so loudness is not reported.");
    }
    const flags = Array.isArray(sum.flags) ? (sum.flags as string[]) : [];
    const stretches = Array.isArray(sum.low_level_stretches) ? sum.low_level_stretches.length : 0;
    return {
      headline: `median ${sum.median_speech_dbfs ?? "–"} dBFS while speaking`,
      text:
        `Speech level ranged from about ${sum.p10_speech_dbfs ?? "–"} to ${sum.p90_speech_dbfs ?? "–"} dBFS (peak ${sum.peak_dbfs ?? "–"} dBFS). ` +
        (flags.length
          ? `Flags: ${flags.includes("clipping") ? "some clipping" : ""}${flags.length > 1 ? ", " : ""}${flags.includes("low_level") ? `${stretches} very quiet stretch${stretches === 1 ? "" : "es"}` : ""}.`
          : "No clipping and no long very quiet stretches were found."),
    };
  }
  if (metric === "B3") {
    if (typeof sum.facing_share !== "number") {
      const noFace = typeof sum.no_face_share !== "number" || sum.no_face_share >= 0.995;
      return notMeasured(
        noFace
          ? "No face was found in the sampled frames."
          : "Too few sampled frames could be measured to say how often the head faced the camera.",
      );
    }
    return {
      headline: `${pct(sum.facing_share)} of the time facing the camera`,
      text: `When a face was visible, the head was turned toward the camera ${pct(sum.facing_share)} of the time. No face was visible in ${pct(sum.no_face_share)} of sampled frames. This is head direction only, not eye contact.`,
    };
  }
  if (metric === "B2") {
    const band = String(sum.band ?? "insufficient");
    return {
      headline:
        band === "insufficient"
          ? "not enough clear clips"
          : `${band.charAt(0).toUpperCase()}${band.slice(1)} of the checked clips show illustrating gestures`,
      text:
        band === "insufficient"
          ? `${sum.segments_checked ?? 0} of your most active clips were checked, but too few could be labelled clearly to give a band.`
          : `Among ${sum.segments_checked ?? 0} of your most active ${sum.segment_s ?? 10}-second clips, the share labelled as illustrating gestures falls in the "${band}" band.`,
    };
  }
  if (metric === "D1") {
    const w = evs.filter((e) => typeof e.value?.words === "number");
    if (w.length) {
      const words = w.map((e) => e.value.words as number);
      const most = w[words.indexOf(Math.max(...words))];
      return {
        headline: `${round(mean(words), 1)} words per slide (mean)`,
        text: `Across ${w.length} slides: ${w.map((e) => `slide ${e.value.slide}: ${e.value.words}`).join(", ")}. The densest is slide ${most.value.slide}.`,
      };
    }
  }
  if (metric === "D2") {
    const o = evs.filter((e) => typeof e.value?.overlap_share === "number");
    if (o.length) {
      const shares = o.map((e) => e.value.overlap_share as number);
      return {
        headline: `${pct(mean(shares))} of slide words also spoken (mean)`,
        text: `Share of each slide's content words that were also spoken while it was up: ${o.map((e) => `slide ${e.value.slide}: ${pct(e.value.overlap_share)}`).join(", ")}.`,
      };
    }
  }
  if (metric === "D3") {
    if (typeof sum.n_slides !== "number") return notMeasured("No slide timing could be measured for this talk.");
    return {
      headline: `${sum.n_slides ?? "–"} slides, typical ${sum.median_dwell_s ?? "–"} s each`,
      text: `Your typical slide stayed up about ${sum.median_dwell_s ?? "–"} s. The longest was slide ${sum.longest_slide ?? "–"} and the shortest slide ${sum.shortest_slide ?? "–"}, compared with your own typical slide.`,
    };
  }
  if (metric === "D1b") {
    const counts = (sum.counts ?? {}) as Record<string, number>;
    return {
      headline: `${counts.assertion_evidence ?? 0} of ${sum.slides_total ?? "–"} slides use a headline + visual`,
      text: `Layout labels: ${Object.entries(counts).map(([k, n]) => `${k.replace("_", " ")}: ${n}`).join(", ") || "none"}.`,
    };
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
