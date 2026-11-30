"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import ReportView from "./ReportView";
import { getSessionStatus } from "../../lib/api";
import { deleteSession, loadReport } from "./payload";
import type { ReportPayload } from "./payload";

const POLL_MS = 3000;
const MAX_STATUS_FAILURES = 4;

type LoaderState =
  | { kind: "loading" }
  | { kind: "working"; stage: string | null; progress: number }
  | { kind: "error"; message: string }
  | { kind: "ready"; report: ReportPayload }
  | { kind: "deleted" };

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
            setState({ kind: "error", message: s.error || "The analysis did not finish." });
          } else {
            setState({ kind: "working", stage: s.stage, progress: s.progress });
            timer = setTimeout(poll, POLL_MS);
          }
        })
        .catch(() => {
          if (!live) return;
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
  if (state.kind === "deleted") return <p role="status">This session was deleted from this computer.</p>;
  if (state.kind === "working") {
    const pct = Math.round(Math.min(1, Math.max(0, state.progress)) * 100);
    return (
      <div role="status" className="muted">
        <p>
          Analysing your talk... {state.stage ? `stage: ${state.stage} ` : ""}({pct}%)
        </p>
        <p>The first run on a computer without a graphics card can take several minutes.</p>
      </div>
    );
  }
  if (state.kind === "error") return <p role="alert">{state.message}</p>;
  return (
    <ReportView
      report={state.report}
      caveats={state.report.caveats}
      mediaUrl={`/api/session/${encodeURIComponent(id)}/media`}
      onDelete={async () => {
        await deleteSession(id);
        setState({ kind: "deleted" });
      }}
    />
  );
}

export default function ReportPage() {
  return (
    <main className="wide">
      <Suspense fallback={<p className="muted">Loading report...</p>}>
        <ReportLoader />
      </Suspense>
    </main>
  );
}
