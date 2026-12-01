import { fmtTime } from "../../components/profile/summarize";
import type { Summary } from "../../components/profile/summarize";

/** One stat tile: the card headline split into a big value and a small unit. */
export interface Tile {
  metric: string;
  label: string;
  value: string;
  unit: string;
  sub: string;
  tier: Summary["tier"];
  status: Summary["status"];
  experimental: boolean;
}

const NUMBER = /^(.*?)(-?\d+(?:\.\d+)?(?::\d+|%)?)(.*)$/;

/** Split a summarize() headline into value + unit. Reuses its numbers; never adds new ones. */
export function splitHeadline(headline: string): { value: string; unit: string } {
  // Illustrative-gesture band: "Some of the checked clips show illustrating gestures".
  const band = /^(None|Some|Many) (of the checked clips .+)$/.exec(headline);
  if (band) return { value: band[1], unit: band[2] };
  const m = NUMBER.exec(headline);
  if (!m) return { value: headline, unit: "" };
  const before = m[1].trim();
  // Keep the unit short: drop trailing "(mean)" / ", 1.2 per minute" detail (the sub-line covers it).
  const after = m[3].split(/[(,]/)[0].trim();
  return { value: m[2], unit: after || before };
}

/** First sentence of the card text, used as the tile's one-line context. */
export function firstSentence(text: string): string {
  const m = /^(.+?[.!?])(\s|$)/.exec(text);
  return (m ? m[1] : text).trim();
}

export function toTiles(summaries: Summary[]): Tile[] {
  return summaries.map((s) => ({
    metric: s.metric,
    label: s.title,
    ...splitHeadline(s.headline),
    sub: firstSentence(s.text),
    tier: s.tier,
    status: s.status,
    experimental: s.display === "experimental",
  }));
}

/** Talk length as m:ss from the latest event end time. */
export function talkLength(events: { t_end: number }[]): string | null {
  const ends = events.map((e) => e.t_end).filter((t) => Number.isFinite(t));
  if (!ends.length) return null;
  return fmtTime(Math.max(...ends));
}
