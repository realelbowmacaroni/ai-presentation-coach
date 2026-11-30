import { ApiError } from "../../lib/api";
import type { ProfileEvent } from "../../components/profile";

/** The AI-note label. The backend sends the same text in `ai_tag`. */
export const AI_TAG = "AI-written, unvalidated";

export interface PayloadObservation {
  area: string;
  text: string;
  t_start: number;
  t_end: number;
  quote: string;
}

/** Mirrors the backend ReportPayload (the UI projection after the firewall). */
export interface ReportPayload {
  session_id: string;
  pipeline_version: string;
  config_hash: string;
  talk_type: "deck" | "voice_only";
  context: string;
  overall_score: null;
  events: ProfileEvent[];
  observations: PayloadObservation[];
  ai_tag: string | null;
  what_we_did_not_assess: string[];
  /** Caveat text by caveat key, served from the config. Empty if absent. */
  caveats: Record<string, string>;
}

/**
 * Validate a report payload. Rejects any payload with a non-null overall_score
 * and drops shadow ratings and M3 events if they somehow arrive.
 */
export function parsePayload(raw: unknown): ReportPayload {
  if (typeof raw !== "object" || raw === null) {
    throw new ApiError("Report payload is not an object");
  }
  const obj = { ...(raw as Record<string, unknown>) };
  if (obj.overall_score !== null) {
    throw new ApiError("Report payload rejected: overall_score must be null");
  }
  delete obj.shadow_ratings;
  const events = Array.isArray(obj.events) ? (obj.events as Record<string, unknown>[]) : [];
  obj.events = events
    .filter((e) => e.measurement_status !== "M3" && e.display !== "shadow")
    .map((e) => {
      const rest = { ...e };
      delete rest.shadow_ratings;
      return rest;
    });
  obj.observations = Array.isArray(obj.observations) ? obj.observations : [];
  obj.what_we_did_not_assess = Array.isArray(obj.what_we_did_not_assess) ? obj.what_we_did_not_assess : [];
  const rawCaveats = obj.caveats;
  const caveats: Record<string, string> = {};
  if (typeof rawCaveats === "object" && rawCaveats !== null && !Array.isArray(rawCaveats)) {
    for (const [k, v] of Object.entries(rawCaveats)) if (typeof v === "string") caveats[k] = v;
  }
  obj.caveats = caveats;
  return obj as unknown as ReportPayload;
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export async function loadReport(sessionId: string): Promise<ReportPayload> {
  const res = await fetch(`${BASE}/api/session/${encodeURIComponent(sessionId)}/json`);
  if (!res.ok) throw new ApiError("Report request failed", res.status);
  return parsePayload(await res.json());
}

/** Delete the stored report and any kept video for this session. */
export async function deleteSession(sessionId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/session/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError("Delete request failed", res.status);
}

/** Session length: the latest end time among events and observations. */
export function inferDuration(p: ReportPayload): number {
  const ends = [...p.events.map((e) => e.t_end), ...p.observations.map((o) => o.t_end)];
  return ends.length ? Math.max(...ends) : 0;
}

/** Manifest entries may be ids (snake_case) or full text; show ids as words. */
export function manifestText(entry: string): string {
  if (/\s/.test(entry)) return entry;
  const words = entry.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
