import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const getSessionStatus = vi.fn();
const loadReport = vi.fn();

vi.mock("next/navigation", () => ({
  useSearchParams: () => ({ get: () => "s1" }),
}));
vi.mock("../../lib/api", () => ({
  getSessionStatus: (...a: unknown[]) => getSessionStatus(...a),
  mediaUrl: (id: string) => `/api/session/${encodeURIComponent(id)}/media`,
}));
vi.mock("./payload", () => ({ loadReport: (...a: unknown[]) => loadReport(...a) }));
const reportViewProps = vi.fn();
vi.mock("./ReportView", () => ({
  default: (props: unknown) => {
    reportViewProps(props);
    return <p>REPORT RENDERED</p>;
  },
}));

import ReportPage from "./page";

const running = { status: "running", progress: 0.4, stage: "transcribe", error: null };

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("report page polling", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    getSessionStatus.mockReset();
    loadReport.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows progress while running, then renders the report when done", async () => {
    getSessionStatus
      .mockResolvedValueOnce(running)
      .mockResolvedValueOnce({ status: "done", progress: 1, stage: "done", error: null });
    loadReport.mockResolvedValue({});
    render(<ReportPage />);
    await tick(0);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByText(/writing down what you said/i)).toHaveAttribute("aria-current", "step");
    expect(loadReport).not.toHaveBeenCalled();
    await tick(3000);
    expect(loadReport).toHaveBeenCalledWith("s1");
    expect(screen.getByText("REPORT RENDERED")).toBeInTheDocument();
  });

  it("passes the report caveats to ReportView", async () => {
    getSessionStatus.mockResolvedValue({ status: "done", progress: 1, stage: "done", error: null });
    loadReport.mockResolvedValue({ caveats: { wpm_no_target: "Context." } });
    render(<ReportPage />);
    await tick(0);
    expect(reportViewProps).toHaveBeenCalledWith(
      expect.objectContaining({ caveats: { wpm_no_target: "Context." } }),
    );
  });

  it("maps a job error name to a plain sentence in an alert", async () => {
    getSessionStatus.mockResolvedValue({ status: "error", progress: 0.2, stage: "failed", error: "ModelNotInstalledError" });
    render(<ReportPage />);
    await tick(0);
    expect(screen.getByRole("alert")).toHaveTextContent(/speech models are not installed/i);
    expect(screen.getByRole("alert")).not.toHaveTextContent("ModelNotInstalledError");
    expect(loadReport).not.toHaveBeenCalled();
  });

  it("says the report is gone on a 404 without retrying", async () => {
    getSessionStatus.mockRejectedValue(Object.assign(new Error("nope"), { status: 404 }));
    render(<ReportPage />);
    await tick(0);
    expect(screen.getByRole("alert")).toHaveTextContent(/no longer available.*until the app closes/i);
    expect(screen.getByRole("link", { name: /upload a talk again/i })).toBeInTheDocument();
    await tick(10000);
    expect(getSessionStatus).toHaveBeenCalledTimes(1);
  });

  it("does not treat a null error field on a running status as a failure", async () => {
    getSessionStatus.mockResolvedValue(running);
    render(<ReportPage />);
    await tick(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("retries failed status requests before showing an error", async () => {
    getSessionStatus.mockRejectedValue(new Error("network"));
    render(<ReportPage />);
    await tick(0);
    expect(screen.queryByRole("alert")).toBeNull();
    await tick(9000);
    expect(getSessionStatus).toHaveBeenCalledTimes(4);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("stops polling after unmount", async () => {
    getSessionStatus.mockResolvedValue(running);
    const { unmount } = render(<ReportPage />);
    await tick(0);
    expect(getSessionStatus).toHaveBeenCalledTimes(1);
    unmount();
    await tick(10000);
    expect(getSessionStatus).toHaveBeenCalledTimes(1);
  });
});
