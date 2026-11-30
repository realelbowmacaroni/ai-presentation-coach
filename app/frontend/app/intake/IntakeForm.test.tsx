import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import IntakeForm from "./IntakeForm";
import { ApiError } from "../../lib/api";

const video = () => new File(["v"], "talk.mp4", { type: "video/mp4" });
const pdf = () => new File(["p"], "deck.pdf", { type: "application/pdf" });

function upload(label: RegExp | string, file: File) {
  const input = screen.getByLabelText(label) as HTMLInputElement;
  fireEvent.change(input, { target: { files: [file] } });
}

afterEach(() => vi.unstubAllGlobals());

describe("IntakeForm", () => {
  it("infers no-deck without a PDF and deck with one", () => {
    render(<IntakeForm submit={vi.fn()} />);
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/No-deck/);
    upload(/Deck as PDF/, pdf());
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/Deck talk/);
  });

  it("offers the Props / Demo / Mixed override only for no-deck talks", () => {
    render(<IntakeForm submit={vi.fn()} />);
    fireEvent.click(screen.getByLabelText("Demo"));
    expect(screen.getByLabelText("Demo")).toBeChecked();
    upload(/Deck as PDF/, pdf());
    expect(screen.queryByLabelText("Demo")).toBeNull();
  });

  function stubFetch() {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ session_id: "s1" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("sends delivery_override=props through the real submitIntake", async () => {
    const fetchMock = stubFetch();
    const onDone = vi.fn();
    render(<IntakeForm onDone={onDone} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByLabelText("Props"));
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    const form = fetchMock.mock.calls[0][1].body as FormData;
    expect(form.get("delivery_override")).toBe("props");
    expect(form.get("talk_type")).toBe("voice_only");
    expect(form.has("slide_times")).toBe(false);
  });

  it("sends no delivery_override when a PDF is attached", async () => {
    const fetchMock = stubFetch();
    const onDone = vi.fn();
    render(<IntakeForm onDone={onDone} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByLabelText("Props"));
    upload(/Deck as PDF/, pdf());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    const form = fetchMock.mock.calls[0][1].body as FormData;
    expect(form.has("delivery_override")).toBe(false);
    expect(form.get("talk_type")).toBe("deck");
  });

  it("shows a plain-language error with no technical detail when the upload fails", async () => {
    const submit = vi.fn().mockRejectedValue(new ApiError("Request failed: /api/intake", 500));
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Nothing was analysed/);
    expect(alert).not.toHaveTextContent(/api\/intake|500/);
  });

  it("asks for a video when none is chosen", async () => {
    const submit = vi.fn();
    render(<IntakeForm submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Choose a video/);
    expect(submit).not.toHaveBeenCalled();
  });

  it("sends the typed goal through the real submitIntake", async () => {
    const fetchMock = stubFetch();
    const onDone = vi.fn();
    render(<IntakeForm onDone={onDone} />);
    upload(/Video file/, video());
    fireEvent.change(screen.getByLabelText("Goal or rubric (optional)"), {
      target: { value: "Explain the method clearly" },
    });
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    const form = fetchMock.mock.calls[0][1].body as FormData;
    expect(form.get("goal")).toBe("Explain the method clearly");
  });

  it("sends no goal when the field is left blank", async () => {
    const fetchMock = stubFetch();
    const onDone = vi.fn();
    render(<IntakeForm onDone={onDone} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    const form = fetchMock.mock.calls[0][1].body as FormData;
    expect(form.has("goal")).toBe(false);
  });
});
