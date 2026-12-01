import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ConsentForm from "./ConsentForm";
import { FALLBACK_COPY, loadCopy } from "./copy";
import { peekPendingUpload, setPendingUpload } from "../../lib/pendingUpload";

const continueBtn = () => screen.getByRole("button", { name: /^Continue to upload/ });

afterEach(() => vi.unstubAllGlobals());

describe("ConsentForm", () => {
  it("includes the AI explainer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ title: "What the AI does", lines: ["A line."], provider: "gemini", provider_label: "Google Gemini", provider_line: "", key_set: false }),
          { status: 200 },
        ),
      ),
    );
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn()} />);
    expect(await screen.findByTestId("ai-explainer")).toBeInTheDocument();
  });

  it("gives each checkbox an accessible name from its visible label", () => {
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn()} />);
    expect(screen.getByRole("checkbox", { name: FALLBACK_COPY.metricsOnlyLabel })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: FALLBACK_COPY.acknowledge })).toBeInTheDocument();
  });

  it("keeps Continue disabled until acknowledged", () => {
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn()} />);
    expect(continueBtn()).toBeDisabled();
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    expect(continueBtn()).toBeEnabled();
  });

  it("sends Metrics-Only when the toggle is on", async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const onDone = vi.fn();
    render(<ConsentForm copy={FALLBACK_COPY} save={save} onDone={onDone} />);
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.metricsOnlyLabel));
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    fireEvent.click(continueBtn());
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(save).toHaveBeenCalledWith({ version: FALLBACK_COPY.version, metrics_only: true });
  });

  it("starts Metrics-Only ticked when the saved setting is on", async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const onDone = vi.fn();
    const { rerender } = render(<ConsentForm copy={FALLBACK_COPY} save={save} onDone={onDone} />);
    rerender(<ConsentForm copy={FALLBACK_COPY} savedMetricsOnly save={save} onDone={onDone} />);
    expect(screen.getByLabelText(FALLBACK_COPY.metricsOnlyLabel)).toBeChecked();
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    fireEvent.click(continueBtn());
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(save).toHaveBeenCalledWith({ version: FALLBACK_COPY.version, metrics_only: true });
  });

  it("defaults Metrics-Only to off", async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ConsentForm copy={FALLBACK_COPY} save={save} />);
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    fireEvent.click(continueBtn());
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save).toHaveBeenCalledWith({ version: FALLBACK_COPY.version, metrics_only: false });
  });

  it("renders the supplied copy, discloses egress and auto-delete, and never claims improvement", () => {
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn()} />);
    expect(screen.getByText(FALLBACK_COPY.egress)).toBeInTheDocument();
    expect(screen.getByText(FALLBACK_COPY.autoDelete)).toBeInTheDocument();
    for (const ban of FALLBACK_COPY.bans) expect(screen.getByText(ban)).toBeInTheDocument();
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\b(improve|better speaker|reduce|fewer fillers)\b/i);
  });

  it("says reports stay only until the app closes and names the real save buttons", () => {
    expect(FALLBACK_COPY.autoDelete).not.toMatch(/until you delete the session/i);
    expect(FALLBACK_COPY.autoDelete).toContain("only until you close the app");
    expect(FALLBACK_COPY.autoDelete).toContain("Save as PDF");
    expect(FALLBACK_COPY.autoDelete).toContain("Download JSON");
  });

  it("shows an error when saving fails", async () => {
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn().mockRejectedValue(new Error("x"))} />);
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    fireEvent.click(continueBtn());
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be saved/);
  });
});

describe("ConsentForm cancel (#316)", () => {
  it("drops a recording dropped on Home when the user cancels", () => {
    setPendingUpload(new File(["x"], "talk.mp4", { type: "video/mp4" }));
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn()} />);
    fireEvent.click(screen.getByRole("link", { name: "Cancel" }));
    expect(peekPendingUpload()).toBeNull();
  });

  it("keeps the dropped recording when the user continues", async () => {
    const file = new File(["x"], "talk.mp4", { type: "video/mp4" });
    setPendingUpload(file);
    const onDone = vi.fn();
    render(<ConsentForm copy={FALLBACK_COPY} save={vi.fn().mockResolvedValue(undefined)} onDone={onDone} />);
    fireEvent.click(screen.getByLabelText(FALLBACK_COPY.acknowledge));
    fireEvent.click(continueBtn());
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(peekPendingUpload()).toBe(file);
    setPendingUpload(null);
  });
});

describe("loadCopy", () => {
  it("prefers complete API copy and falls back otherwise", async () => {
    const api = { ...FALLBACK_COPY, title: "From API" };
    const ok = vi.fn().mockResolvedValue({ ok: true, json: async () => api });
    expect((await loadCopy(ok as unknown as typeof fetch)).title).toBe("From API");
    const partial = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ title: "x" }) });
    expect(await loadCopy(partial as unknown as typeof fetch)).toBe(FALLBACK_COPY);
    const down = vi.fn().mockRejectedValue(new Error("offline"));
    expect(await loadCopy(down as unknown as typeof fetch)).toBe(FALLBACK_COPY);
  });
});
