"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { PROVIDER_CHOICES, hasAnyKey, httpSettingsApi, maskedHint, usesCodexCli } from "./client";
import type { SettingsApi, SettingsView } from "./client";
import styles from "./settings.module.css";

export interface SettingsPanelProps {
  api?: SettingsApi;
}

export default function SettingsPanel({ api = httpSettingsApi }: SettingsPanelProps) {
  const [view, setView] = useState<SettingsView | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api
      .load()
      .then((v) => live && setView(v))
      .catch(() => live && setError("Settings could not be loaded."));
    return () => {
      live = false;
    };
  }, [api]);

  async function push(update: Parameters<SettingsApi["save"]>[0], done: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      setView(await api.save(update));
      setNotice(done);
    } catch {
      setError("Your change could not be saved.");
    } finally {
      setDraft(""); // the typed key is never kept after a save attempt
      setBusy(false);
    }
  }

  function base(v: SettingsView) {
    return { keep_media_default: v.keep_media_default, metrics_only: v.metrics_only };
  }

  function onSave(ev: FormEvent) {
    ev.preventDefault();
    const key = draft.trim();
    if (!view || !key) return;
    // The key is saved for the provider shown in the picker.
    void push({ ...base(view), api_key: key, llm_provider: view.llm_provider ?? undefined }, "Key saved.");
  }

  if (!view) {
    return error ? (
      <p role="alert" className={styles.alert}>
        {error}
      </p>
    ) : (
      <p className="muted">Loading settings...</p>
    );
  }

  const codex = usesCodexCli(view);
  const noKey = !hasAnyKey(view) && !codex;

  return (
    <div className={styles.panel}>
      {error && (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      {(noKey || view.metrics_only) && (
        <p data-testid="metrics-only-banner" className="note">
          <strong>Metrics-Only.</strong>{" "}
          {noKey
            ? "No key is set, so nothing is sent to any outside service. The report shows measurements only."
            : "Metrics-Only is on, so nothing is sent to any outside service even though a key is stored."}
        </p>
      )}

      <label>
        AI provider{" "}
        <select
          name="llm_provider"
          value={view.llm_provider ?? ""}
          disabled={busy}
          onChange={(e) =>
            e.target.value && void push({ ...base(view), llm_provider: e.target.value }, "Provider saved.")
          }
        >
          {!view.llm_provider && <option value="">Choose a provider</option>}
          {PROVIDER_CHOICES.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
      </label>
      {codex && (
        <p data-testid="codex-note" className="muted">
          No key needed. Uses the Codex command-line tool signed in with ChatGPT on this PC.
        </p>
      )}

      <form className={styles.form} onSubmit={onSave}>
        <p data-testid="stored-key">
          {view.api_key_set ? (
            <>
              Stored key: <code>{maskedHint(view.api_key_masked)}</code>
            </>
          ) : (
            <span className="muted">No key stored.</span>
          )}
        </p>

        <label>
          {view.api_key_set ? "Replace key" : "API key"}{" "}
          <input
            type="password"
            name="api_key"
            autoComplete="off"
            disabled={codex}
            spellCheck={false}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
        </label>

        <div className={styles.actions}>
          <button type="submit" className="primary" disabled={busy || codex || !view.llm_provider || !draft.trim()}>
            {view.api_key_set ? "Replace key" : "Save key"}
          </button>
          {view.api_key_set && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void push({ ...base(view), api_key: "" }, "Key cleared.")}
            >
              Clear key
            </button>
          )}
        </div>
        {!view.llm_provider && <p className="muted">Choose which provider the key is for first.</p>}
        <p className="muted">The key is sent once to your local backend and is never shown again.</p>
      </form>

      <label className={styles.row}>
        <input
          type="checkbox"
          checked={view.metrics_only}
          disabled={busy}
          onChange={(e) =>
            void push({ ...base(view), metrics_only: e.target.checked }, "Setting saved.")
          }
        />
        <span>Metrics-Only (never send anything to an outside service)</span>
      </label>
    </div>
  );
}
