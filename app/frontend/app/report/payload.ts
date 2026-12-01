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

export interface PayloadChecklistItem {
  criterion: string;
  met: boolean;
  claim_timestamps: number[];
}

/** Checklist copy from the config; the UI has no text of its own. */
export interface ChecklistLabels {
  heading: string;
  observed: string;
  not_observed: string;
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
  /** Evaluated HITL checklist; empty when there is nothing to show. */
  checklist: PayloadChecklistItem[];
  /** Config copy for the checklist; null hides the checklist. */
  checklist_labels: ChecklistLabels | null;
  /** Metrics-Only: the approved list as the user wrote it, not evaluated. */
  unevaluated_checklist: string[];
  /** Config sentence saying why the list was not evaluated. */
  checklist_note: string | null;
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
  const items = parseChecklist(obj.checklist);
  const labels = parseLabels(obj.checklist_labels);
  // The user's own list, shown without results. It needs no AI tag because nothing AI-made is on it.
  const own = Array.isArray(obj.unevaluated_checklist)
    ? (obj.unevaluated_checklist as unknown[]).filter((c): c is string => typeof c === "string" && c.trim() !== "")
    : [];
  const note = typeof obj.checklist_note === "string" && obj.checklist_note.trim() ? obj.checklist_note : null;
  const shownOwn = items.length === 0 && labels && note ? own : [];
  obj.unevaluated_checklist = shownOwn;
  obj.checklist_note = shownOwn.length > 0 ? note : null;
  // Fail closed: a second check after the backend firewall.
  if (obj.ai_tag !== AI_TAG || !labels || items.length === 0) {
    obj.checklist = [];
    obj.checklist_labels = shownOwn.length > 0 ? labels : null;
  } else {
    obj.checklist = items;
    obj.checklist_labels = labels;
  }
  return obj as unknown as ReportPayload;
}

function parseChecklist(raw: unknown): PayloadChecklistItem[] {
  if (!Array.isArray(raw)) return [];
  const out: PayloadChecklistItem[] = [];
  for (const r of raw) {
    if (typeof r !== "object" || r === null) continue;
    const { criterion, met, claim_timestamps: ts } = r as Record<string, unknown>;
    if (typeof criterion !== "string" || !criterion.trim() || typeof met !== "boolean") continue;
    if (!Array.isArray(ts) || !ts.every((t) => typeof t === "number" && Number.isFinite(t) && t >= 0)) continue;
    out.push({ criterion, met, claim_timestamps: ts as number[] });
  }
  return out;
}

function parseLabels(raw: unknown): ChecklistLabels | null {
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return null;
  const { heading, observed, not_observed } = raw as Record<string, unknown>;
  const ok = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
  return ok(heading) && ok(observed) && ok(not_observed) ? { heading, observed, not_observed } : null;
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export async function loadReport(sessionId: string): Promise<ReportPayload> {
  const res = await fetch(`${BASE}/api/session/${encodeURIComponent(sessionId)}/json`);
  if (!res.ok) throw new ApiError("Report request failed", res.status);
  return parsePayload(await res.json());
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
