import { render, screen } from "@testing-library/react";
import Progress, { stageIndex } from "./Progress";

describe("Progress", () => {
  it("marks the current stage and shows the percentage", () => {
    render(<Progress status={{ status: "running", progress: 0.6, stage: "gesture", error: null }} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "60");
    expect(screen.getByText(/gestures and facing/i)).toHaveAttribute("aria-current", "step");
    expect(screen.getByText(/writing down what you said/i)).toHaveAttribute("data-state", "done");
  });

  it("explains a queued job", () => {
    render(<Progress status={{ status: "queued", progress: 0, stage: null, error: null }} />);
    expect(screen.getByText(/waiting for the previous talk/i)).toBeInTheDocument();
  });

  it("shows a clear failure with a way back", () => {
    render(<Progress status={{ status: "error", progress: 0.1, stage: "failed", error: "MediaError" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/could not be analysed/i);
    expect(screen.getByRole("alert")).not.toHaveTextContent(/MediaError/);
    expect(screen.getByRole("link", { name: /try another upload/i })).toBeInTheDocument();
  });

  it("explains a missing model in plain words", () => {
    render(<Progress status={{ status: "error", progress: 0.1, stage: "failed", error: "ModelNotInstalledError" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/speech models are not installed/i);
  });

  it("maps unknown stages to -1", () => {
    expect(stageIndex(null)).toBe(-1);
    expect(stageIndex("nope")).toBe(-1);
  });

  it("shows a plain-word fallback notice when the backend sends one", () => {
    const msg = "Speech-to-text ran on the CPU instead of the GPU because the GPU ran out of memory.";
    render(<Progress status={{ status: "running", progress: 0.3, stage: "transcribe", error: null, notice: msg }} />);
    expect(screen.getByTestId("progress-notice")).toHaveTextContent(msg);
  });

  it("omits the notice box when no fallback notice is present", () => {
    render(<Progress status={{ status: "running", progress: 0.3, stage: "transcribe", error: null, notice: null }} />);
    expect(screen.queryByTestId("progress-notice")).toBeNull();
  });
});
