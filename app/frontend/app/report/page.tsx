"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import ReportView from "./ReportView";
import { deleteSession, loadReport } from "./payload";
import type { ReportPayload } from "./payload";

function ReportLoader() {
  const id = useSearchParams().get("session");
  const [state, setState] = useState<
    { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; report: ReportPayload } | { kind: "deleted" }
  >({ kind: "loading" });

  useEffect(() => {
    if (!id) return;
    let live = true;
    loadReport(id)
      .then((report) => live && setState({ kind: "ready", report }))
      .catch(() => live && setState({ kind: "error", message: "This report could not be loaded." }));
    return () => {
      live = false;
    };
  }, [id]);

  if (!id) return <p className="muted">No session was chosen.</p>;
  if (state.kind === "loading") return <p className="muted">Loading report...</p>;
  if (state.kind === "deleted") return <p role="status">This session was deleted from this computer.</p>;
  if (state.kind === "error") return <p role="alert">{state.message}</p>;
  return (
    <ReportView
      report={state.report}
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
