import { ApiError } from "../../lib/api";
import type { LlmProviderInfo, Settings } from "../../lib/api";

/** GET /api/settings. The backend stores one key and only ever returns a masked tail. */
export interface SettingsView extends Settings {
  /** For the selected provider. */
  api_key_set: boolean;
  api_key_masked: string | null;
  llm_providers?: LlmProviderInfo[];
  /** Words for the Test key button, served from thresholds.yaml (`settings.test_key`). */
  test_key_copy?: TestKeyCopy;
}

/** `{provider}` in a reason's text stands for the provider label. */
export interface TestKeyCopy {
  button: string;
  button_busy: string;
  failed_to_run: string;
  unsaved_provider: string;
  reasons: Record<string, string>;
}

/** POST /api/settings/test-key. Only `ok` and a `reason`; never the key or the provider's answer. */
export interface KeyTestResult {
  ok: boolean;
  reason: string;
}

/** PUT /api/settings. `api_key`: a string stores it, "" clears it, omitted leaves it. It is saved under `llm_provider`. */
export interface SettingsUpdate extends Settings {
  api_key?: string;
}

export interface SettingsApi {
  load: () => Promise<SettingsView>;
  save: (update: SettingsUpdate) => Promise<SettingsView>;
  /** One minimal request with the saved key of the selected provider. */
  testKey?: () => Promise<KeyTestResult>;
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
  testKey: async () => {
    const res = await fetch(`${BASE}/api/settings/test-key`, { method: "POST" });
    if (!res.ok) throw new ApiError("Request failed: /api/settings/test-key", res.status);
    return (await res.json()) as KeyTestResult;
  },
};

/** Show at most the last four characters of whatever the backend sent. */
export function maskedHint(masked: string | null): string {
  const tail = (masked ?? "").replace(/^\.+/, "").slice(-4);
  return `••••${tail}`;
}

export function hasAnyKey(view: SettingsView): boolean {
  return view.api_key_set;
}
