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
  const keySet = view ? (current && !onSaved ? current.key_set : view.api_key_set) : false;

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

  const noKey = !keySet;
  // Words for the "Keep the video" checkbox, served from thresholds.yaml (`settings.keep_media`).
  const keepCopy = (view as SettingsView & { keep_media_copy?: { label: string; detail: string } })
    .keep_media_copy;
  const copy = view.test_key_copy;
  const testOff = view.metrics_only
    ? (copy?.reasons.metrics_only ?? null)
    : !onSaved
      ? (copy?.unsaved_provider ?? null)
      : null;

  async function onTest() {
    if (!api.testKey || !copy) return;
    setTesting(true);
    setTestResult(null);
    try {
      const r = await api.testKey();
      const text = copy.reasons[r.reason] ?? copy.failed_to_run;
      setTestResult({ ok: r.ok, message: text.replace("{provider}", providerLabel) });
    } catch {
      setTestResult({ ok: false, message: copy.failed_to_run });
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
              {noKey
                ? "No key is set, so the AI service is not used. The report shows measurements only."
                : "Metrics-Only is on, so the AI service is not used even though a key is stored."}
            </>
          ) : (
            <>
              <strong>AI notes are off.</strong>{" "}
              Add a key below to turn them on. Until then the AI service is not used and the report shows
              measurements only.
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
              onChange={(e) => {
                setPicked(e.target.value);
                setTestResult(null); // a result belongs to the provider it was run for
              }}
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

        <div className={styles.actions}>
          <button type="submit" className={`primary ${styles.go}`} disabled={busy || !draft.trim()}>
            {keySet ? "Replace key" : "Save key"}
          </button>
          {!onSaved && keySet && (
            <button
              type="button"
              className={styles.go}
              disabled={busy}
              onClick={() => void push(base(view), "Provider saved.")}
            >
              Use this provider
            </button>
          )}
          {keySet && api.testKey && copy && (
            <button
              type="button"
              className={styles.go}
              disabled={busy || testing || testOff !== null}
              onClick={() => void onTest()}
            >
              {testing ? copy.button_busy : copy.button}
            </button>
          )}
          {keySet && (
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
        {keySet && api.testKey && testOff && (
          <p data-testid="test-key-off" className="muted">
            {testOff.replace("{provider}", providerLabel)}
          </p>
        )}
        {testResult && (
          <p role="status" data-testid="test-key-result" className={testResult.ok ? undefined : "note"}>
            {testResult.message}
          </p>
        )}
        <p className="muted">The key is sent once to your local backend and is never shown again.</p>
      </form>

      <section className={`card ${styles.form}`} aria-labelledby="privacy-h">
        <h2 id="privacy-h">Privacy</h2>
        <label className={styles.row}>
          <input
            type="checkbox"
            checked={view.metrics_only}
            disabled={busy}
            onChange={(e) =>
              // No llm_provider: a provider picked but not confirmed with "Use this provider"
              // must not be saved by this switch.
              void push(
                { keep_media_default: view.keep_media_default, metrics_only: e.target.checked },
                "Setting saved.",
              )
            }
          />
          <span>Metrics-Only (no AI or filler services)</span>
        </label>
        {keepCopy?.label && (
          <>
            <label className={styles.row}>
              <input
                type="checkbox"
                checked={view.keep_media_default}
                disabled={busy}
                aria-describedby="keep-media-detail"
                onChange={(e) =>
                  void push(
                    { keep_media_default: e.target.checked, metrics_only: view.metrics_only },
                    "Setting saved.",
                  )
                }
              />
              <span>{keepCopy.label}</span>
            </label>
            <p id="keep-media-detail" className="muted">
              {keepCopy.detail}
            </p>
          </>
        )}
      </section>

      <AiExplainer key={explainerKey} />
    </div>
  );
}
