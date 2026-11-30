import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BackButton from "./BackButton";

const back = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ back, push }) }));

describe("BackButton", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    back.mockClear();
    push.mockClear();
  });

  it("goes to / when there is no history", () => {
    vi.spyOn(window.history, "length", "get").mockReturnValue(1);
    render(<BackButton />);
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(push).toHaveBeenCalledWith("/");
    expect(back).not.toHaveBeenCalled();
  });

  it("calls router.back() when there is history", () => {
    vi.spyOn(window.history, "length", "get").mockReturnValue(3);
    render(<BackButton />);
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(back).toHaveBeenCalledTimes(1);
    expect(push).not.toHaveBeenCalled();
  });
});
