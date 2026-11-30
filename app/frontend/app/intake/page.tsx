"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AiExplainer from "../../components/AiExplainer";
import { getSettings } from "../../lib/api";
import IntakeForm from "./IntakeForm";
import styles from "./intake.module.css";

export default function IntakePage() {
  const router = useRouter();
  // Saved Metrics-Only setting: the checklist is never drafted and the upload is
  // marked metrics-only. The server also enforces this for the draft route.
  const [metricsOnly, setMetricsOnly] = useState(false);
  useEffect(() => {
    let live = true;
    getSettings()
      .then((s) => {
        if (live) setMetricsOnly(Boolean(s.metrics_only));
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);
  return (
    <main className={styles.page}>
      <p className={styles.eyebrow}>New upload</p>
      <h1>Tell us about this practice</h1>
      <p className="muted">This produces a descriptive profile of your talk. There is no overall score.</p>
      <AiExplainer />
      <IntakeForm
        metricsOnly={metricsOnly}
        onDone={(id) => {
          router.push(`/report/?session=${encodeURIComponent(id)}`);
        }}
      />
    </main>
  );
}