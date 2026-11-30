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
