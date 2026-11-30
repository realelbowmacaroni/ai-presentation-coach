"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import AiExplainer from "../../components/AiExplainer";
import { postConsent } from "./copy";
import type { ConsentChoice, ConsentCopy } from "./copy";
import styles from "./consent.module.css";

export interface ConsentFormProps {
  copy: ConsentCopy;
  savedMetricsOnly?: boolean;
  save?: (choice: ConsentChoice) => Promise<void>;
  onDone?: (choice: ConsentChoice) => void;
}

export default function ConsentForm({ copy, savedMetricsOnly = false, save = (c) => postConsent(c), onDone }: ConsentFormProps) {
  const [acknowledged, setAcknowledged] = useState(false);
  // The saved setting seeds the box (it can arrive after first render) until the user touches it.
  const [userChoice, setUserChoice] = useState<boolean | null>(null);
  const metricsOnly = userChoice ?? savedMetricsOnly;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault();
    if (!acknowledged) return;
    const choice: ConsentChoice = { version: copy.version, metrics_only: metricsOnly };
    setBusy(true);
    setError(null);
    try {
      await save(choice);
      onDone?.(choice);
    } catch {
      setError("Your choice could not be saved. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={styles.form} onSubmit={onSubmit}>
      <p className="note">{copy.noClaims}</p>
      {error && (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      )}

      <section className="card" aria-labelledby="egress-h">
        <h2 id="egress-h">What leaves this computer</h2>
        <p>{copy.egress}</p>
        <label className={styles.row}>
          <input
            type="checkbox"
            id="metrics-only-cb"
            aria-labelledby="metrics-only-label"
            name="metrics_only"
            aria-label={copy.metricsOnlyLabel}
            checked={metricsOnly}
            onChange={(e) => setUserChoice(e.target.checked)}
          />
          <span id="metrics-only-label">{copy.metricsOnlyLabel}</span>
        </label>
        <p className="muted">{copy.metricsOnlyDetail}</p>
      </section>

      <AiExplainer />

      <section className="card" aria-labelledby="delete-h">
        <h2 id="delete-h">Storage</h2>
        <p>{copy.autoDelete}</p>
      </section>

      <section className="card" aria-labelledby="bans-h">
        <h2 id="bans-h">What this tool does not do</h2>
        <ul>
          {copy.bans.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      </section>

      <label className={`${styles.row} ${styles.ack}`}>
        <input
          type="checkbox"
          id="acknowledge-cb"
          aria-labelledby="acknowledge-label"
          name="acknowledge"
          aria-label={copy.acknowledge}
          checked={acknowledged}
          onChange={(e) => setAcknowledged(e.target.checked)}
        />
        <span id="acknowledge-label">{copy.acknowledge}</span>
      </label>

      <div>
        <button type="submit" className={`primary ${styles.go}`} disabled={!acknowledged || busy}>
          Continue <span aria-hidden="true">→</span>
        </button>
      </div>
    </form>
  );
}
