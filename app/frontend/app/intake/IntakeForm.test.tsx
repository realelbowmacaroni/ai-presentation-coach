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
    expect(screen.queryByTestId("talk-type")).toBeNull();
    upload(/Video file/, video());
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/No-deck/);
    upload(/Deck as PDF/, pdf());
    expect(screen.getByTestId("talk-type")).toHaveTextContent(/Deck talk/);
  });

  it("shows a drop zone first, then a selected-file card with name, size and Change", () => {
    render(<IntakeForm submit={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Choose a video" })).toBeInTheDocument();
    expect(screen.queryByTestId("video-card")).toBeNull();
    upload(/Video file/, new File(["x".repeat(2048)], "talk.mp4", { type: "video/mp4" }));
    const card = screen.getByTestId("video-card");
    expect(card).toHaveTextContent("talk.mp4");
    expect(card).toHaveTextContent("2.0 KB");
    expect(screen.getByRole("button", { name: "Change video" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Choose a video" })).toBeNull();
  });

  it("offers the setting as a radio group of four cards and sends the chosen value", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    const group = screen.getByRole("group", { name: /Setting/ });
    expect(group).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByRole("radio", { name: /Class/ })).toBeChecked();
    for (const name of [/Pitch/, /Lab \/ research/, /Other/]) {
      expect(screen.getByRole("radio", { name })).not.toBeChecked();
    }
    fireEvent.click(screen.getByRole("radio", { name: /Lab \/ research/ }));
    expect(screen.getByRole("radio", { name: /Lab \/ research/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Class/ })).not.toBeChecked();
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ setting: "lab" });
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

  it("keeps the visual-aids choice optional", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ talkType: "voice_only", visualAids: null });
  });

  it("shows the PDF card, sends it as a deck talk, and can remove it again", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    upload(/Deck as PDF/, pdf());
    expect(screen.getByTestId("pdf-card")).toHaveTextContent("deck.pdf");
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ talkType: "deck", visualAids: null });
    expect(submit.mock.calls[0][0].pdf.name).toBe("deck.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Remove PDF" }));
    expect(screen.queryByTestId("pdf-card")).toBeNull();
    expect(screen.getByRole("button", { name: /Add a PDF/ })).toBeInTheDocument();
  });

  it("summarises what the profile will include for the chosen inputs", () => {
    render(<IntakeForm submit={vi.fn()} />);
    const list = screen.getByTestId("profile-includes");
    expect(list).toHaveTextContent(/Pace, pauses, pitch and loudness/);
    expect(list).toHaveTextContent(/gesture/);
    expect(list).toHaveTextContent(/No slide measures: no PDF attached/);
    upload(/Deck as PDF/, pdf());
    expect(list).not.toHaveTextContent(/No slide measures/);
    expect(list).toHaveTextContent(/Slides: words per slide/);
    expect(list).not.toHaveTextContent(/\b(good|bad|poor|grade|score)\b/i);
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

  it("rejects a non-media recording and a non-PDF deck in plain language", () => {
    render(<IntakeForm submit={vi.fn()} />);
    upload(/Video file/, new File(["t"], "notes.txt", { type: "text/plain" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/video or audio/);
    upload(/Deck as PDF/, new File(["t"], "deck.pptx", { type: "application/octet-stream" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/must be a PDF/);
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
