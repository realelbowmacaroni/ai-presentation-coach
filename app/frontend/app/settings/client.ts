import { ApiError } from "../../lib/api";
import type { Settings } from "../../lib/api";

/** GET /api/settings. The backend stores one key and only ever returns a masked tail. */
export interface SettingsView extends Settings {
  api_key_set: boolean;
  api_key_masked: string | null;
  /** Which AI provider the key is for, or "codex_cli" (no key). Null until chosen. */
  llm_provider?: string | null;
}

/** PUT /api/settings. `api_key`: a string stores it, "" clears it, omitted leaves it. */
export interface SettingsUpdate extends Settings {
  api_key?: string;
  llm_provider?: string;
}

/** Where the AI notes come from. The key belongs to the provider chosen here. */
export const PROVIDER_CHOICES: { value: string; label: string }[] = [
  { value: "openai", label: "OpenAI" },
  { value: "anthropic", label: "Anthropic" },
  { value: "gemini", label: "Gemini" },
  { value: "openrouter", label: "OpenRouter" },
  { value: "codex_cli", label: "Codex CLI (ChatGPT sign-in on this PC)" },
];

export const CODEX_CLI = "codex_cli";

export interface SettingsApi {
  load: () => Promise<SettingsView>;
  save: (update: SettingsUpdate) => Promise<SettingsView>;
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

async function call(init?: RequestInit): Promise<SettingsView> {
  const res = await fetch(`${BASE}/api/settings`, init);
  if (!res.ok) throw new ApiError("Request failed: /api/settings", res.status);
  return (await res.json()) as SettingsView;
}

export const httpSettingsApi: SettingsApi = {
  load: () => call(),
  save: (update) =>
    call({
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }),
};

/** Show at most the last four characters of whatever the backend sent. */
export function maskedHint(masked: string | null): string {
  const tail = (masked ?? "").replace(/^\.+/, "").slice(-4);
  return `••••${tail}`;
}

export function hasAnyKey(view: SettingsView): boolean {
  return view.api_key_set;
}

/** Codex CLI needs no key, so the report can still carry AI notes without one. */
export function usesCodexCli(view: SettingsView): boolean {
  return view.llm_provider === CODEX_CLI;
}
