import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CriteriaEditor from "./CriteriaEditor";

afterEach(() => vi.unstubAllGlobals());

function stubDraft(criteria: string[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ available: true, criteria, ai_tag: "AI-assisted, unvalidated", prompt_version: "v1" }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    ),
  );
}

async function drafted(criteria: string[], onApproved = vi.fn()) {
  stubDraft(criteria);
  render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={onApproved} />);
  fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
  await screen.findByRole("button", { name: "Approve checklist" });
  return onApproved;
}

describe("CriteriaEditor", () => {
  it("blocks approval while an item is blank and says so", async () => {
    const onApproved = await drafted(["First", "Second"]);
    fireEvent.change(screen.getByLabelText("Checklist item 2"), { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
    expect(screen.getByRole("status")).toHaveTextContent(/empty items/);
    expect(screen.getByTestId("criteria-state")).toHaveTextContent(/Not approved/);
    expect(screen.getByLabelText("Checklist item 2")).toHaveFocus();
    expect(onApproved).not.toHaveBeenCalledWith(["First", ""]);
    expect(onApproved).not.toHaveBeenCalledWith(["First"]);
  });

  it("focuses the new row after Add item and a neighbour after delete", async () => {
    await drafted(["First", "Second"]);
    fireEvent.click(screen.getByRole("button", { name: "Add item" }));
    await waitFor(() => expect(screen.getByLabelText("Checklist item 3")).toHaveFocus());
    fireEvent.click(screen.getByRole("button", { name: "Delete checklist item 1" }));
    await waitFor(() => expect(screen.getByLabelText("Checklist item 1")).toHaveFocus());
    expect(screen.getByLabelText("Checklist item 1")).toHaveValue("Second");
  });

  it("moves focus to Add item after deleting the last row", async () => {
    await drafted(["Only"]);
    fireEvent.click(screen.getByRole("button", { name: "Delete checklist item 1" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Add item" })).toHaveFocus());
  });

  it("will not approve an empty list", async () => {
    await drafted([]);
    fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
    expect(screen.getByRole("status")).toHaveTextContent(/at least one item/);
    expect(screen.getByTestId("criteria-state")).toHaveTextContent(/Not approved/);
  });

  it("reports the approved list upward and null after an edit", async () => {
    const onApproved = await drafted(["First"]);
    fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
    expect(onApproved).toHaveBeenLastCalledWith(["First"]);
    expect(screen.getByRole("status")).toHaveTextContent(/approved/i);
    fireEvent.change(screen.getByLabelText("Checklist item 1"), { target: { value: "First!" } });
    expect(onApproved).toHaveBeenLastCalledWith(null);
    expect(screen.getByRole("status")).toHaveTextContent(/not approved/i);
  });

  it("shows a plain fallback when the draft request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 500 })));
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    expect(await screen.findByTestId("criteria-unavailable")).toHaveTextContent(/could not be drafted/);
  });
});

describe("CriteriaEditor too-long goal (#316)", () => {
  it("shows the server reason instead of the generic failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "The goal or rubric is too long." }), {
          status: 422,
          headers: { "content-type": "application/json" },
        }),
      ),
    );
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    expect(await screen.findByTestId("criteria-unavailable")).toHaveTextContent("The goal or rubric is too long.");
  });
});
