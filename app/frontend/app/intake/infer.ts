import type { DeliveryOverride, TalkType } from "../../lib/api";

export type VisualAids = DeliveryOverride;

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

/** Human-readable file size, e.g. "214 MB". */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let v = bytes / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v >= 10 ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

/** What the profile will describe for these inputs. Descriptive only, no targets. */
export function profileIncludes(hasPdf: boolean): string[] {
  return [
    "Pace, pauses, pitch and loudness",
    "Filler words, gesture and facing the camera (experimental)",
    hasPdf ? "Slides: words per slide and how much of each slide you speak to, from your PDF" : "No slide measures: no PDF attached",
  ];
}
