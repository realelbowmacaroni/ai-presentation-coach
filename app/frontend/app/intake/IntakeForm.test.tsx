import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import IntakeForm from "./IntakeForm";
import { ApiError } from "../../lib/api";

const video = () => new File(["v"], "talk.mp4", { type: "video/mp4" });
const pdf = () => new File(["p"], "deck.pdf", { type: "application/pdf" });

function upload(label: RegExp | string, file: File) {
  const input = screen.getByLabelText(label) as HTMLInputElement;
  fireEvent.change(input, { target: { files: [file] } });
}

describe("IntakeForm", () => {
  it("infers no-deck without a PDF and deck with one", () => {
    render(<IntakeForm submit={vi.fn()} />);
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/No-deck/);
    upload(/Deck as PDF/, pdf());
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/Deck talk/);
  });

  it("offers the Props / Demo / Mixed override only for no-deck talks and sends it", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    const onDone = vi.fn();
    render(<IntakeForm submit={submit} onDone={onDone} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByLabelText("Demo"));
    expect(screen.getByLabelText("Demo")).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    expect(submit.mock.calls[0][0]).toMatchObject({ talkType: "voice_only", visualAids: "demo" });
    upload(/Deck as PDF/, pdf());
    expect(screen.queryByLabelText("Demo")).toBeNull();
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

  it("sends the optional start offset (m:ss or seconds) and rejects bad values", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    const field = screen.getByLabelText(/Start analysing at/);
    fireEvent.change(field, { target: { value: "-5" } });
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Start time/);
    expect(submit).not.toHaveBeenCalled();
    fireEvent.change(field, { target: { value: "1:30" } });
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ tStartOffsetS: 90 });
  });

  it("asks for a video when none is chosen", async () => {
    const submit = vi.fn();
    render(<IntakeForm submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Choose a video/);
    expect(submit).not.toHaveBeenCalled();
  });
});
