import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearConsent, hasConsented, markConsented } from "../../lib/consentGate";
import IntakePage from "./page";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace }) }));

const submitIntake = vi.fn();
const getSettings = vi.fn();
vi.mock("../../lib/api", async (orig) => ({
  ...(await orig<typeof import("../../lib/api")>()),
  submitIntake: (...args: unknown[]) => submitIntake(...args),
  getSettings: (...args: unknown[]) => getSettings(...args),
}));

function chooseVideoAndSubmit() {
  const input = screen.getByLabelText(/Video file/) as HTMLInputElement;
  fireEvent.change(input, {
    target: { files: [new File(["v"], "talk.mp4", { type: "video/mp4" })] },
  });
  fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
}

describe("IntakePage", () => {
  afterEach(() => vi.unstubAllGlobals());

  beforeEach(() => {
    push.mockReset();
    replace.mockReset();
    markConsented(); // these tests start after the consent step
    submitIntake.mockReset();
    getSettings.mockReset();
    getSettings.mockResolvedValue({ keep_media_default: false, metrics_only: false });
  });

  it("shows the AI explainer above the form", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ title: "What the AI does", lines: ["A line."], provider: "gemini", provider_label: "Google Gemini", provider_line: "", key_set: false }),
          { status: 200 },
        ),
      ),
    );
    render(<IntakePage />);
    expect(await screen.findByTestId("ai-explainer")).toBeInTheDocument();
  });

  it("goes to the report after a successful upload", async () => {
    submitIntake.mockResolvedValue({ session_id: "a b/1" });
    render(<IntakePage />);
    chooseVideoAndSubmit();
    await waitFor(() => expect(push).toHaveBeenCalledWith("/report/?session=a%20b%2F1"));
  });

  it("stays on the page when the upload fails", async () => {
    submitIntake.mockRejectedValue(new Error("boom"));
    render(<IntakePage />);
    chooseVideoAndSubmit();
    await screen.findByRole("alert");
    expect(push).not.toHaveBeenCalled();
  });

  it("passes the saved Metrics-Only setting to the form and the upload", async () => {
    getSettings.mockResolvedValue({ keep_media_default: false, metrics_only: true });
    submitIntake.mockResolvedValue({ session_id: "s1" });
    render(<IntakePage />);
    await screen.findByTestId("criteria-metrics-only");
    expect(screen.queryByRole("button", { name: /suggest checklist/i })).toBeNull();
    chooseVideoAndSubmit();
    await waitFor(() => expect(submitIntake).toHaveBeenCalled());
    expect(submitIntake.mock.calls[0][0]).toMatchObject({ metricsOnly: true, approvedCriteria: null });
  });

  it("sends the user to the consent step when the page is opened directly", async () => {
    clearConsent();
    render(<IntakePage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/consent/"));
    expect(screen.queryByLabelText(/Video file/)).toBeNull();
    expect(submitIntake).not.toHaveBeenCalled();
  });

  it("uses up the consent after a successful upload", async () => {
    submitIntake.mockResolvedValue({ session_id: "s1" });
    render(<IntakePage />);
    chooseVideoAndSubmit();
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(hasConsented()).toBe(false);
  });

  it("keeps the consent when the upload fails, so the user can retry", async () => {
    submitIntake.mockRejectedValue(new Error("boom"));
    render(<IntakePage />);
    chooseVideoAndSubmit();
    await screen.findByRole("alert");
    expect(hasConsented()).toBe(true);
  });

  it("sends the saved keep-the-video setting with the upload", async () => {
    getSettings.mockResolvedValue({ keep_media_default: true, metrics_only: false });
    submitIntake.mockResolvedValue({ session_id: "s1" });
    render(<IntakePage />);
    await waitFor(() => expect(getSettings).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 0));
    chooseVideoAndSubmit();
    await waitFor(() => expect(submitIntake).toHaveBeenCalled());
    expect(submitIntake.mock.calls[0][0]).toMatchObject({ keepMedia: true });
  });

  it("does not ask to keep the video when the saved setting is off", async () => {
    submitIntake.mockResolvedValue({ session_id: "s1" });
    render(<IntakePage />);
    await new Promise((r) => setTimeout(r, 0));
    chooseVideoAndSubmit();
    await waitFor(() => expect(submitIntake).toHaveBeenCalled());
    expect(submitIntake.mock.calls[0][0].keepMedia).toBeFalsy();
  });
});
