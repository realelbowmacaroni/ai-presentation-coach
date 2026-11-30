import type { TalkType } from "../../lib/api";

export type VisualAids = "props" | "demo" | "mixed";

export const VISUAL_AIDS: { value: VisualAids; label: string }[] = [
  { value: "props", label: "Props" },
  { value: "demo", label: "Demo" },
  { value: "mixed", label: "Mixed" },
];

/** A deck talk is one with a PDF; otherwise the talk is analysed as voice-only (no deck). */
export function inferTalkType(pdf: File | null): TalkType {
  return pdf ? "deck" : "voice_only";
}

export function isPdf(file: File): boolean {
  return file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
}

export function isMedia(file: File): boolean {
  return /^(video|audio)\//.test(file.type) || /\.(mp4|mov|mkv|webm|m4a|wav)$/i.test(file.name);
}

/** Seconds ("90", "12.5") or m:ss / h:mm:ss. Blank means 0. Returns null when invalid or negative. */
export function parseStartOffset(text: string): number | null {
  const t = text.trim();
  if (!t) return 0;
  if (/^\d+(\.\d+)?$/.test(t)) return Number(t);
  const m = /^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$/.exec(t);
  if (!m) return null;
  const [h, min, sec] = [Number(m[1] ?? 0), Number(m[2]), Number(m[3])];
  if (min >= 60 || sec >= 60) return null;
  return h * 3600 + min * 60 + sec;
}
