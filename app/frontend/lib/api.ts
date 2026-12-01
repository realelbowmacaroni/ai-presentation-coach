/**
 * Typed stub client for the backend routes. Types mirror the session/event
 * shape (section 4.3). Route paths are provisional until the backend API lands.
 * No thresholds or caveat copy live here: the backend sends caveat keys and text.
 */

export type TalkType = "deck" | "voice_only";
export type Setting = "class" | "pitch" | "lab" | "other";
export type EvidenceTier = "E1" | "E2" | "E3" | "E4";
/** M3 (known unreliable) never reaches the UI, so it is not in this union. */
export type MeasurementStatus = "M1" | "M2";
export type Display = "measured" | "experimental";
export type SessionState = "queued" | "running" | "done" | "error";

/** Speech-only override for no-deck talks (Props / Demo / Mixed). */
export type DeliveryOverride = "props" | "demo" | "mixed";

export interface IntakeRequest {
  video: File;
  pdf?: File | null;
  consent: boolean;
  keepMedia?: boolean;
  metricsOnly?: boolean;
  talkType: TalkType;
  setting: Setting;
  /** 1-click override offered when no deck is attached; speech only, zero visual grading. */
  deliveryOverride?: DeliveryOverride | null;
  /** Optional one-line goal or pasted rubric. Stored only; not graded or sent to a model yet. */
  goal?: string | null;
  /** Checklist the user explicitly approved. Omit (or pass null/empty) to send nothing. */
  approvedCriteria?: string[] | null;
}

export interface CriteriaDraftAvailable {
  available: true;
  criteria: string[];
  /** Label to show beside the list, as sent by the server. */
  ai_tag: string;
  prompt_version: string;
}

export interface CriteriaDraftUnavailable {
  available: false;
  reason:
    | "metrics_only"
    | "no_key"
    | "provider_error"
    | "provider_off"
    | "busy"
    | "no_credit"
    | "bad_key";
  /** Plain-language explanation, as sent by the server. */
  message: string;
  criteria: [];
  ai_tag: string;
}

export type CriteriaDraft = CriteriaDraftAvailable | CriteriaDraftUnavailable;

export interface IntakeResponse {
  session_id: string;
}

export interface SessionStatus {
  status: SessionState;
  progress: number;
  stage: string | null;
  error: string | null;
}

export interface SeriesPoint {
  t: number;
  v: number;
}

export interface SessionEvent {
  id: string;
  metric: string;
  t_start: number;
  t_end: number;
  value: Record<string, unknown>;
  evidence_tier: EvidenceTier;
  measurement_status: MeasurementStatus;
  display: Display;
  caveat_key: string | null;
}

export interface MetricResult {
  section: Display;
  evidence_tier: EvidenceTier;
  measurement_status: MeasurementStatus;
  title: string;
  summary: Record<string, unknown>;
  flags: unknown[];
  caveat_key: string | null;
  series?: SeriesPoint[];
}

export interface Observation {
  area: string;
  text: string;
  /** Always labelled "AI-written, unvalidated" when rendered. */
  times: number[];
  quotes: string[];
}

export interface Report {
  session_id: string;
  pipeline_version: string;
  config_hash: string;
  talk_type: TalkType;
  context: Setting;
  duration_s: number;
  /** Always null. There is no composite grade. */
  overall_score: null;
  metrics: Record<string, MetricResult>;
  events: SessionEvent[];
  observations: Observation[];
  not_assessed: string[];
  errors: { metric: string; message: string }[];
}

export interface Settings {
  keep_media_default: boolean;
  metrics_only: boolean;
  /** Selected keyed provider id. Optional on writes: omit to leave it unchanged. */
  llm_provider?: string;
}

/** One selectable keyed provider, in server order. */
export interface LlmProviderInfo {
  id: string;
  label: string;
  recommended: boolean;
  key_set: boolean;
}

/** GET /api/ai: plain-words copy about what the AI does, served from the config. */
export interface AiInfo {
  title: string;
  lines: string[];
  provider: string;
  provider_label: string;
  provider_line: string;
  key_set: boolean;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    /** The server's plain-language reason (FastAPI `detail`), when it sent a string. */
    readonly detail?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function errorDetail(res: Response): Promise<string | undefined> {
  try {
    const detail = ((await res.json()) as { detail?: unknown }).detail;
    return typeof detail === "string" && detail ? detail : undefined;
  } catch {
    return undefined;
  }
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** Kept-video URL for report playback, built on the same API base as every other call. */
export function mediaUrl(sessionId: string): string {
  return `${BASE}/api/session/${encodeURIComponent(sessionId)}/media`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) throw new ApiError(`Request failed: ${path}`, res.status, await errorDetail(res));
  return (await res.json()) as T;
}

/**
 * Validate and project a report payload for the UI. Rejects any payload whose
 * overall_score is not null, and strips shadow ratings and M3 events.
 */
export function parseReport(raw: unknown): Report {
  if (typeof raw !== "object" || raw === null) {
    throw new ApiError("Report payload is not an object");
  }
  const obj = { ...(raw as Record<string, unknown>) };
  if (obj.overall_score !== null) {
    throw new ApiError("Report payload rejected: overall_score must be null");
  }
  delete obj.shadow_ratings;
  const events = Array.isArray(obj.events) ? (obj.events as { measurement_status?: string }[]) : [];
  obj.events = events.filter((e) => e.measurement_status !== "M3");
  return obj as unknown as Report;
}

export function submitIntake(req: IntakeRequest): Promise<IntakeResponse> {
  const form = new FormData();
  form.set("video", req.video);
  if (req.pdf) form.set("pdf", req.pdf);
  if (req.consent) form.set("consent", "1");
  if (req.keepMedia) form.set("keep_media", "1");
  if (req.metricsOnly) form.set("metrics_only", "1");
  form.set("talk_type", req.talkType);
  form.set("setting", req.setting);
  if (req.deliveryOverride) form.set("delivery_override", req.deliveryOverride);
  const goal = req.goal?.trim();
  if (goal) form.set("goal", goal);
  if (req.approvedCriteria && req.approvedCriteria.length > 0) {
    form.set("approved_criteria", JSON.stringify(req.approvedCriteria));
  }
  return request<IntakeResponse>("/api/intake", { method: "POST", body: form });
}

/** Ask the server to draft a yes/no checklist from the goal. Callers must not use this in Metrics-Only mode. */
export function draftCriteria(goal: string, metricsOnly: boolean): Promise<CriteriaDraft> {
  return request<CriteriaDraft>("/api/criteria/draft", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ goal, metrics_only: metricsOnly }),
  });
}

/**
 * Read the text out of a rubric file (.txt, .md, .pdf). The server does this locally and keeps
 * nothing. A rejected file throws an Error carrying the server's own message.
 */
export async function extractRubric(file: File): Promise<{ text: string; chars: number }> {
  const form = new FormData();
  form.set("file", file);
  const res = await fetch(`${BASE}/api/criteria/extract`, { method: "POST", body: form });
  if (!res.ok) {
    let detail: unknown;
    try {
      detail = ((await res.json()) as { detail?: unknown }).detail;
    } catch {
      detail = undefined;
    }
    throw new Error(
      typeof detail === "string" && detail ? detail : "The rubric file could not be read. Try another file or paste the text.",
    );
  }
  return (await res.json()) as { text: string; chars: number };
}
export function getSessionStatus(sessionId: string): Promise<SessionStatus> {
  return request<SessionStatus>(`/api/session/${encodeURIComponent(sessionId)}/status`);
}

export async function getReport(sessionId: string): Promise<Report> {
  const raw = await request<unknown>(`/api/session/${encodeURIComponent(sessionId)}/json`);
  return parseReport(raw);
}

export function getSettings(): Promise<Settings> {
  return request<Settings>("/api/settings");
}

export function getAiInfo(): Promise<AiInfo> {
  return request<AiInfo>("/api/ai");
}

export function updateSettings(next: Settings): Promise<Settings> {
  return request<Settings>("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(next),
  });
}

/** A rubric template saved on this computer only. */
export interface RubricTemplate {
  id: string;
  name: string;
  criteria: string[];
}

export interface RubricTemplateList {
  templates: RubricTemplate[];
  max_templates: number;
  max_name_chars: number;
  local_only_note: string;
  copy: Record<string, string>;
}

export function listRubricTemplates(): Promise<RubricTemplateList> {
  return request<RubricTemplateList>("/api/criteria/templates");
}

export function saveRubricTemplate(name: string, criteria: string[]): Promise<RubricTemplate> {
  return request<RubricTemplate>("/api/criteria/templates", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, criteria }),
  });
}

export function renameRubricTemplate(id: string, name: string): Promise<RubricTemplate> {
  return request<RubricTemplate>(`/api/criteria/templates/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function deleteRubricTemplate(id: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/api/criteria/templates/${encodeURIComponent(id)}`, { method: "DELETE" });
}
