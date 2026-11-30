"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import AiExplainer from "../../components/AiExplainer";
import { httpSettingsApi, maskedHint } from "./client";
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
  const [picked, setPicked] = useState<string | null>(null);
  const [explainerKey, setExplainerKey] = useState(0);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);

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
      const next = await api.save(update);
      setView(next);
      setPicked(null);
      setExplainerKey((k) => k + 1);
      setNotice(done);
      setTestResult(null);
    } catch {
      setError("Your change could not be saved.");
    } finally {
      setDraft(""); // the typed key is never kept after a save attempt
      setBusy(false);
    }
  }

  const providers = view?.llm_providers ?? [];
  const saved = view?.llm_provider || "";
  const provider =
    picked ?? (saved || providers.find((p) => p.recommended)?.id || providers[0]?.id || "");
  const current = providers.find((p) => p.id === provider);
  const providerLabel = current?.label ?? "";
  const onSaved = !!view && provider === (saved || provider);
  const keyless = current?.needs_key === false;
  const keySet = view ? (current && !onSaved ? current.key_set : view.api_key_set) : false;
  const ready = keyless || keySet;

  function base(v: SettingsView) {
    return {
      keep_media_default: v.keep_media_default,
      metrics_only: v.metrics_only,
      ...(provider ? { llm_provider: provider } : {}),
    };
  }

  function onSave(ev: FormEvent) {
    ev.preventDefault();
    const key = draft.trim();
    if (!view || !key) return;
    void push({ ...base(view), api_key: key }, "Key saved.");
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

  const noKey = !ready;
  const testOff = view.metrics_only
    ? "Test key is off because Metrics-Only is on. Nothing is sent to any outside service."
    : noKey
      ? "Save a key first to test it."
      : !onSaved
        ? "Choose Use this provider first, then test it."
        : null;

  async function onTest() {
    if (!api.testKey) return;
    setTesting(true);
    setTestResult(null);
    try {
      const r = await api.testKey();
      setTestResult({ ok: r.ok, message: r.message });
    } catch {
      setTestResult({ ok: false, message: "The key could not be tested. Try again." });
    } finally {
      setTesting(false);
    }
  }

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
          {view.metrics_only ? (
            <>
              <strong>Metrics-Only.</strong>{" "}
              {noKey && !keyless
                ? "Nothing is sent to any outside service. The report shows measurements only."
                : keyless
                  ? "Metrics-Only is on, so the Codex CLI is not used and nothing is sent to any outside service."
                  : "Metrics-Only is on, so nothing is sent to any outside service even though a key is stored."}
            </>
          ) : (
            <>
              <strong>AI notes are off.</strong>{" "}
              Add a key below to turn them on. Until then nothing is sent to any outside service and the report
              shows measurements only.
            </>
          )}
        </p>
      )}

      <form className={`card ${styles.form}`} onSubmit={onSave} aria-labelledby="ai-key-h">
        <h2 id="ai-key-h">AI notes</h2>
        {providers.length > 0 && (
          <label className={styles.field}>
            <span>AI provider</span>
            <select
              name="llm_provider"
              value={provider}
              disabled={busy}
              onChange={(e) => setPicked(e.target.value)}
            >
              {providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                  {p.recommended ? " (recommended)" : ""}
                </option>
              ))}
            </select>
          </label>
        )}

        {keyless && (
          <p data-testid="cli-note">
            {view.cli_note ||
              "Uses the codex command already signed in on this computer, so no key is needed. It sends your transcript and metric summaries to OpenAI through that command."}
          </p>
        )}

        {!keyless && (
        <p data-testid="stored-key">
          {keySet ? (
            <>
              Stored key{providerLabel ? ` for ${providerLabel}` : ""}:{" "}
              {onSaved ? <code>{maskedHint(view.api_key_masked)}</code> : "key set"}
            </>
          ) : (
            <span className="muted">No key stored{providerLabel ? ` for ${providerLabel}` : ""}.</span>
          )}
        </p>
        )}

        {!keyless && (
        <label className={styles.field}>
          <span>{providerLabel ? `${providerLabel} API key` : "API key"}</span>
          <input
            type="password"
            name="api_key"
            autoComplete="off"
            spellCheck={false}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
        </label>
        )}

        <div className={styles.actions}>
          {!keyless && (
            <button type="submit" className={`primary ${styles.go}`} disabled={busy || !draft.trim()}>
              {keySet ? "Replace key" : "Save key"}
            </button>
          )}
          {!onSaved && ready && (
            <button
              type="button"
              className={styles.go}
              disabled={busy}
              onClick={() => void push(base(view), "Provider saved.")}
            >
              Use this provider
            </button>
          )}
          {ready && (
            <button
              type="button"
              className={styles.go}
              disabled={busy || testing || testOff !== null || !api.testKey}
              onClick={() => void onTest()}
            >
              {testing ? "Testing..." : keyless ? "Test connection" : "Test key"}
            </button>
          )}
          {keySet && !keyless && (
            <button
              type="button"
              className={styles.go}
              disabled={busy}
              onClick={() => void push({ ...base(view), api_key: "" }, "Key cleared.")}
            >
              Clear key
            </button>
          )}
        </div>
        {ready && testOff && (
          <p data-testid="test-key-off" className="muted">
            {testOff}
          </p>
        )}
        {testResult && (
          <p role="status" data-testid="test-key-result" className={testResult.ok ? undefined : "note"}>
            {testResult.message}
          </p>
        )}
        {!keyless && (
          <p className="muted">The key is sent once to your local backend and is never shown again.</p>
        )}
      </form>

      <section className={`card ${styles.form}`} aria-labelledby="privacy-h">
        <h2 id="privacy-h">Privacy</h2>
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
      </section>

      <AiExplainer key={explainerKey} />
    </div>
  );
}
