import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import IntakePage from "./page";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const submitIntake = vi.fn();
vi.mock("../../lib/api", async (orig) => ({
  ...(await orig<typeof import("../../lib/api")>()),
  submitIntake: (...args: unknown[]) => submitIntake(...args),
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
});
