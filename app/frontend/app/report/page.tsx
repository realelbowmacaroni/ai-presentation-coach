"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import Progress from "./Progress";
import ReportView from "./ReportView";
import { REPORT_GONE } from "./errors";
import { getSessionStatus, mediaUrl } from "../../lib/api";
import type { SessionStatus } from "../../lib/api";
import { loadReport, parsePayload } from "./payload";
import sampleReport from "../../components/profile/fixtures/real1-report.json";
import styles from "./report.module.css";
import type { ReportPayload } from "./payload";

const POLL_MS = 3000;
const MAX_STATUS_FAILURES = 4;

type LoaderState =
  | { kind: "loading" }
  | { kind: "working"; status: SessionStatus }
  | { kind: "failed"; status: SessionStatus }
  | { kind: "gone" }
  | { kind: "error"; message: string }
  | { kind: "ready"; report: ReportPayload };

function ReportLoader() {
  const id = useSearchParams().get("session");
  const [state, setState] = useState<LoaderState>({ kind: "loading" });

  useEffect(() => {
    if (!id) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;

    const fetchReport = () => {
      loadReport(id)
        .then((report) => live && setState({ kind: "ready", report }))
        .catch(() => live && setState({ kind: "error", message: "This report could not be loaded." }));
    };

    const poll = () => {
      getSessionStatus(id)
        .then((s) => {
          if (!live) return;
          failures = 0;
          if (s.status === "done") {
            fetchReport();
          } else if (s.status === "error") {
            setState({ kind: "failed", status: s });
          } else {
            setState({ kind: "working", status: s });
            timer = setTimeout(poll, POLL_MS);
          }
        })
        .catch((e: unknown) => {
          if (!live) return;
          // An unknown session id: reports last only until the app closes, so do not retry.
          if ((e as { status?: number } | null)?.status === 404) {
            setState({ kind: "gone" });
            return;
          }
          failures += 1;
          if (failures >= MAX_STATUS_FAILURES) {
            setState({ kind: "error", message: "The analysis status could not be checked." });
          } else {
            timer = setTimeout(poll, POLL_MS);
          }
        });
    };

    poll();
    return () => {
      live = false;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [id]);

  if (!id) return <p className="muted">No session was chosen.</p>;
  if (state.kind === "loading") return <p className="muted">Loading report...</p>;
  if (state.kind === "working" || state.kind === "failed") return <Progress status={state.status} />;
  if (state.kind === "gone") {
    return (
      <section role="alert" className="card">
        <p>{REPORT_GONE}</p>
        <Link href="/consent/" className="pill">
          Upload a talk again
        </Link>
      </section>
    );
  }
  if (state.kind === "error") return <p role="alert">{state.message}</p>;
  return (
    <ReportView
      report={state.report}
      caveats={state.report.caveats}
      mediaUrl={mediaUrl(id)}
    />
  );
}

/** The bundled sample profile from Home's "New here?" card. No upload, no server call. */
function SampleReport() {
  const report = parsePayload(sampleReport);
  return (
    <>
      <p className={styles.sampleBanner} role="note">
        Sample profile · not a real result. This is a bundled example of a 3:40 class talk without
        slides. <Link href="/consent/">Upload your own talk</Link>
      </p>
      <ReportView report={report} caveats={report.caveats} />
    </>
  );
}

function ReportOrSample() {
  const sample = useSearchParams().get("sample") === "1";
  return sample ? <SampleReport /> : <ReportLoader />;
}

export default function ReportPage() {
  return (
    <main className="wide">
      <Suspense fallback={<p className="muted">Loading report...</p>}>
        <ReportOrSample />
      </Suspense>
    </main>
  );
}
