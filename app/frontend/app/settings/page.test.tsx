import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SettingsPage from "./page";

vi.mock("./SettingsPanel", () => ({ default: () => <div>panel</div> }));
vi.mock("./HardwareAllocation", () => ({ default: () => <div>hardware</div> }));

describe("SettingsPage", () => {
  it("shows the heading on the narrow form layout, with no plain Back button", () => {
    const { container } = render(<SettingsPage />);
    expect(screen.getByRole("heading", { name: "Your settings" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
    expect(container.querySelector("main.narrow")).not.toBeNull();
    expect(screen.getByText("hardware")).toBeInTheDocument();
  });
});
