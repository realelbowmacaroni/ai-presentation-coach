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

export interface LegendNamed {
  name: string;
  text: string;
}
export interface LegendLane {
  label: string;
  /** Short unit shown under the row label. */
  unit_short: string;
  unit: string;
  shows: string;
}

/** Legend, plain-name and reason-code copy from the config (UI-LEG); the UI has no text of its own. */
export interface Legend {
  heading: string;
  intro: string;
  badges_heading: string;
  tiers: Record<string, LegendNamed>;
  statuses: Record<string, LegendNamed>;
  display: Record<"measured" | "experimental", LegendNamed>;
  not_measured: string;
  not_measured_text: string;
  unnamed_measure: string;
  not_assessed_generic: string;
  timeline: {
    heading: string;
    intro: string;
    time_axis: { label: string; unit: string };
    marks_heading: string;
    marks: Record<string, LegendNamed>;
    lanes_heading: string;
    lanes: Record<string, LegendLane>;
  };
  metric_names: Record<string, string>;
  reasons: Record<string, string>;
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
  what_we_did_not_assess: string[];
  /** Caveat text by caveat key, served from the config. Empty if absent. */
  caveats: Record<string, string>;
  /** Legend and plain-label copy from the config; null hides the legend and falls back to short labels. */
  legend: Legend | null;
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
  obj.legend = parseLegend(obj.legend);
  const items = parseChecklist(obj.checklist);
  const labels = parseLabels(obj.checklist_labels);
  // Fail closed: a second check after the backend firewall.
  if (obj.ai_tag !== AI_TAG || !labels || items.length === 0) {
    obj.checklist = [];
    obj.checklist_labels = null;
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

const isText = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function recordOf<T>(raw: unknown, ok: (v: Record<string, unknown>) => boolean): Record<string, T> | null {
  if (!isRec(raw)) return null;
  for (const v of Object.values(raw)) if (!isRec(v) || !ok(v)) return null;
  return raw as Record<string, T>;
}

/** Fail closed: any missing or malformed piece drops the whole legend. */
export function parseLegend(raw: unknown): Legend | null {
  if (!isRec(raw) || !isRec(raw.timeline) || !isRec(raw.display)) return null;
  const t = raw.timeline;
  const named = (v: Record<string, unknown>) => isText(v.name) && isText(v.text);
  const lane = (v: Record<string, unknown>) => isText(v.label) && isText(v.unit_short) && isText(v.unit) && isText(v.shows);
  const tiers = recordOf<LegendNamed>(raw.tiers, named);
  const statuses = recordOf<LegendNamed>(raw.statuses, named);
  const display = recordOf<LegendNamed>(raw.display, named);
  const marks = recordOf<LegendNamed>(t.marks, named);
  const lanes = recordOf<LegendLane>(t.lanes, lane);
  const axis = t.time_axis;
  const names = raw.metric_names;
  const reasons = raw.reasons;
  const strings = (r: unknown) => isRec(r) && Object.values(r).every(isText);
  if (!tiers || !statuses || !display || !marks || !lanes || !strings(names) || !strings(reasons)) return null;
  if (!display.measured || !display.experimental) return null;
  if (!isRec(axis) || !isText(axis.label) || !isText(axis.unit)) return null;
  const top = [raw.heading, raw.intro, raw.badges_heading, raw.not_measured, raw.not_measured_text, raw.unnamed_measure, raw.not_assessed_generic];
  const sub = [t.heading, t.intro, t.marks_heading, t.lanes_heading];
  if (![...top, ...sub].every(isText)) return null;
  return { ...raw, tiers, statuses, display, metric_names: names, reasons, timeline: { ...t, marks, lanes, time_axis: axis } } as unknown as Legend;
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

/** Manifest entries may be ids (snake_case) or full text; decode raw keys and reason codes. */
export function manifestText(
  entry: string,
  legend?: Partial<Pick<Legend, "not_assessed_generic" | "reasons">> | null,
): string {
  const reasons = legend?.reasons;
  if (!/\s/.test(entry)) {
    if (reasons?.[entry]) return `${reasons[entry]}.`;
    // A bare key is never shown: it becomes the configured generic sentence.
    if (legend?.not_assessed_generic) return legend.not_assessed_generic;
    const words = entry.replace(/_/g, " ");
    return words.charAt(0).toUpperCase() + words.slice(1);
  }
  // Drop a legacy parenthetical raw code such as "(upper_body_not_present)" after plain text,
  // and decode any remaining standalone snake_case code token into a plain sentence.
  const stripped = entry.replace(/\s*\(\s*[a-z0-9]+(?:_[a-z0-9]+)+\s*\)/g, "");
  return stripped.replace(/\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/g, (code) => {
    const plain = reasons?.[code] ?? reasons?.generic;
    return plain ?? code.replace(/_/g, " ");
  });
}
