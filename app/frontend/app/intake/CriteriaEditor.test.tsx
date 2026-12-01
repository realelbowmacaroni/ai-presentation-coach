import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { act } from "react";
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

describe("CriteriaEditor waiting, cancel and disabled state (#321)", () => {
  afterEach(() => vi.useRealTimers());

  function pendingFetch() {
    let resolve: (r: Response) => void = () => {};
    const p = new Promise<Response>((r) => {
      resolve = r;
    });
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(p));
    return (body: unknown) =>
      resolve(new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  }

  it("shows elapsed seconds and a Cancel button while drafting", () => {
    vi.useFakeTimers();
    pendingFetch();
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(screen.getByTestId("criteria-elapsed")).toHaveTextContent("0 s");
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(screen.getByTestId("criteria-elapsed")).toHaveTextContent("3 s");
  });

  it("Cancel stops waiting, says so, and ignores the late answer", async () => {
    const answer = pendingFetch();
    const onApproved = vi.fn();
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={onApproved} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
    expect(screen.getByRole("button", { name: "Suggest checklist" })).toBeEnabled();
    expect(screen.getByTestId("criteria-unavailable")).toHaveTextContent(/cancelled/);
    await act(async () => {
      answer({ available: true, criteria: ["Late item"], ai_tag: "AI-assisted, unvalidated", prompt_version: "v1" });
    });
    expect(screen.queryByLabelText("Checklist item 1")).toBeNull();
    expect(screen.getByTestId("criteria-unavailable")).toHaveTextContent(/cancelled/);
    expect(onApproved).not.toHaveBeenCalledWith(["Late item"]);
  });

  it("a new draft after Cancel is not disturbed by the old late answer", async () => {
    const first = pendingFetch();
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    const second = pendingFetch();
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    await act(async () => {
      first({ available: true, criteria: ["Old"], ai_tag: "AI-assisted, unvalidated", prompt_version: "v1" });
    });
    expect(screen.queryByLabelText("Checklist item 1")).toBeNull();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    await act(async () => {
      second({ available: true, criteria: ["New"], ai_tag: "AI-assisted, unvalidated", prompt_version: "v1" });
    });
    expect(await screen.findByLabelText("Checklist item 1")).toHaveValue("New");
  });

  it("shows the server's unavailable message when it answers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ available: false, reason: "busy", message: "Gemini is busy right now.", criteria: [], ai_tag: "AI-assisted, unvalidated" }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      ),
    );
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
    expect(await screen.findByTestId("criteria-unavailable")).toHaveTextContent("Gemini is busy right now.");
  });

  it("makes the disabled button look disabled when the goal is empty", () => {
    render(<CriteriaEditor goal="  " metricsOnly={false} onApprovedChange={vi.fn()} />);
    const btn = screen.getByRole("button", { name: "Suggest checklist" });
    expect(btn).toBeDisabled();
    expect(btn).toHaveStyle({ opacity: "0.5", cursor: "not-allowed" });
  });

  it("the enabled button has no dimming style", () => {
    render(<CriteriaEditor goal="A goal" metricsOnly={false} onApprovedChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Suggest checklist" })).not.toHaveStyle({ opacity: "0.5" });
  });
});

describe("CriteriaEditor templates", () => {
  const json = (body: unknown) =>
    new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  const listing = (templates: unknown[]) => ({
    templates,
    max_templates: 20,
    max_name_chars: 60,
    local_only_note: "Templates are saved on this computer only.",
    copy: { empty: "No saved templates yet." },
  });

  it("loads a saved template as an unapproved, editable list", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(json(listing([{ id: "t1", name: "Pitch", criteria: ["Opens with a question", "States the ask"] }])));
    vi.stubGlobal("fetch", fetchMock);
    const onApproved = vi.fn();
    render(<CriteriaEditor goal="" metricsOnly={false} onApprovedChange={onApproved} />);
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Use a template" }));
    expect(await screen.findByText(/saved on this computer only/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Use template Pitch" }));
    expect(screen.getByLabelText("Checklist item 1")).toHaveValue("Opens with a question");
    expect(screen.getByTestId("criteria-state")).toHaveTextContent(/Not approved/);
    fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
    expect(onApproved).toHaveBeenLastCalledWith(["Opens with a question", "States the ask"]);
  });

  it("saves the list as a named template and can delete one", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ id: "t2", name: "Mine", criteria: ["One"] }))
      .mockResolvedValueOnce(json(listing([{ id: "t2", name: "Mine", criteria: ["One"] }])))
      .mockResolvedValueOnce(json({ deleted: true }));
    vi.stubGlobal("fetch", fetchMock);
    render(<CriteriaEditor goal="" metricsOnly onApprovedChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Suggest checklist" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Write my own list" }));
    fireEvent.change(screen.getByLabelText("Checklist item 1"), { target: { value: "One" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as template" }));
    fireEvent.change(screen.getByLabelText("Template name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Template saved on this computer."));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ name: "Mine", criteria: ["One"] });
    fireEvent.click(screen.getByRole("button", { name: "Use a template" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete template Mine" }));
    await waitFor(() => expect(screen.getByText("No saved templates yet.")).toBeInTheDocument());
    expect(fetchMock.mock.calls[2][1].method).toBe("DELETE");
  });
});
