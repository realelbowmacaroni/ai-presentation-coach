"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import AiExplainer from "../../components/AiExplainer";
import Icon from "../../components/icons/Icon";
import { clearPendingUpload } from "../../lib/pendingUpload";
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
      <p className={styles.intro}>{copy.noClaims}</p>
      {error && (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      )}

      <section className={styles.block} aria-labelledby="egress-h">
        <h2 id="egress-h">What leaves this computer</h2>
        <p>{copy.egress}</p>
        <label className={styles.row}>
          <input
            type="checkbox"
            id="metrics-only-cb"
            aria-labelledby="metrics-only-label"
            aria-describedby="metrics-only-detail"
            name="metrics_only"
            aria-label={copy.metricsOnlyLabel}
            checked={metricsOnly}
            onChange={(e) => setUserChoice(e.target.checked)}
          />
          <span>
            <b id="metrics-only-label">{copy.metricsOnlyLabel}</b>
            <small id="metrics-only-detail">{copy.metricsOnlyDetail}</small>
          </span>
        </label>
      </section>

      <AiExplainer />

      <section className={styles.block} aria-labelledby="delete-h">
        <h2 id="delete-h">Storage</h2>
        <p className={styles.cline}>
          <Icon name="trash-2" size={16} />
          <span>{copy.autoDelete}</span>
        </p>
      </section>

      <section className={styles.block} aria-labelledby="bans-h">
        <h2 id="bans-h">What this tool does not do</h2>
        <ul className={styles.bans}>
          {copy.bans.map((b) => (
            <li key={b}>
              <Icon name="shield-check" size={14} />
              <span>{b}</span>
            </li>
          ))}
        </ul>
      </section>

      <label className={styles.row}>
        <input
          type="checkbox"
          id="acknowledge-cb"
          aria-labelledby="acknowledge-label"
          name="acknowledge"
          aria-label={copy.acknowledge}
          checked={acknowledged}
          onChange={(e) => setAcknowledged(e.target.checked)}
        />
        <span>
          <b id="acknowledge-label">{copy.acknowledge}</b>
        </span>
      </label>

      <div className={styles.go}>
        <button type="submit" className={`primary ${styles.continue}`} disabled={!acknowledged || busy}>
          Continue to upload <Icon name="arrow-right" size={16} />
        </button>
        {/* Cancelling drops a recording dropped on Home, so it is not preselected on a later upload. */}
        <Link href="/" className={styles.cancel} onClick={() => clearPendingUpload()}>
          Cancel
        </Link>
      </div>
    </form>
  );
}
