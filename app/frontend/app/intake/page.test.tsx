import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import IntakePage from "./page";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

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
  beforeEach(() => {
    push.mockReset();
    submitIntake.mockReset();
    getSettings.mockReset();
    getSettings.mockResolvedValue({ keep_media_default: false, metrics_only: false });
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
});
