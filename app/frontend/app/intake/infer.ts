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

/** File extensions the server accepts for the recording (`VIDEO_EXTS` in `api/intake.py`). */
export const VIDEO_EXTENSIONS = [".mp4", ".mov", ".m4v", ".mkv", ".webm"] as const;

/** Human list for the Upload and Home pages. */
export const VIDEO_TYPES_LABEL = "MP4, MOV, M4V, MKV or WebM";

/** The value for a file input's `accept` attribute. */
export const VIDEO_ACCEPT = `video/*,${VIDEO_EXTENSIONS.join(",")}`;

/**
 * A recording the server will take. The server checks the file extension, so the name decides;
 * audio-only files (M4A, WAV, MP3) are refused here instead of failing after a full upload.
 */
export function isMedia(file: File): boolean {
  const name = file.name.toLowerCase();
  return VIDEO_EXTENSIONS.some((ext) => name.endsWith(ext));
}

/** A file the browser labels as audio, so the message can say audio-only is not supported. */
export function isAudioOnly(file: File): boolean {
  return /^audio\//.test(file.type) || /\.(m4a|wav|mp3|aac|ogg|flac)$/i.test(file.name);
}

/** The message shown when a chosen recording is not a supported video. */
export function unsupportedMediaMessage(file: File): string {
  return isAudioOnly(file)
    ? `Audio-only recordings are not supported yet. Choose a video file (${VIDEO_TYPES_LABEL}).`
    : `That file type is not supported. Choose a video file (${VIDEO_TYPES_LABEL}).`;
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
