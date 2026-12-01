"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AiExplainer from "../../components/AiExplainer";
import { getSettings } from "../../lib/api";
import { clearConsent, hasConsented } from "../../lib/consentGate";
import IntakeForm from "./IntakeForm";
import styles from "./intake.module.css";

export default function IntakePage() {
  const router = useRouter();
  // Upload needs the consent step first; opening this page directly goes to consent.
  const [consented] = useState(hasConsented);
  // Saved Metrics-Only setting: the checklist is never drafted and the upload is
  // marked metrics-only. The server also enforces this for the draft route.
  const [metricsOnly, setMetricsOnly] = useState(false);
  // Saved "keep the video" setting; the server also falls back to it.
  const [keepMedia, setKeepMedia] = useState(false);

  useEffect(() => {
    if (!consented) router.replace("/consent/");
  }, [consented, router]);

  useEffect(() => {
    let live = true;
    getSettings()
      .then((s) => {
        if (!live) return;
        setMetricsOnly(Boolean(s.metrics_only));
        setKeepMedia(Boolean(s.keep_media_default));
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  if (!consented) {
    return (
      <main className={styles.page}>
        <p className="muted" role="status">
          Upload starts with the consent step. Taking you there…
        </p>
      </main>
    );
  }

  return (
    <main className={styles.page}>
      <p className={styles.eyebrow}>New upload</p>
      <h1>Tell us about this practice</h1>
      <p className="muted">This produces a descriptive profile of your talk. There is no overall score.</p>
      <AiExplainer />
      <IntakeForm
        metricsOnly={metricsOnly}
        keepMedia={keepMedia}
        onUploaded={clearConsent}
        onDone={(id) => {
          router.push(`/report/?session=${encodeURIComponent(id)}`);
        }}
      />
    </main>
  );
}
