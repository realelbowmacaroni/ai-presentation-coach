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

  it("offers the Props / Demo / Mixed override only for no-deck talks", () => {
    render(<IntakeForm submit={vi.fn()} />);
    fireEvent.click(screen.getByLabelText("Demo"));
    expect(screen.getByLabelText("Demo")).toBeChecked();
    upload(/Deck as PDF/, pdf());
    expect(screen.queryByLabelText("Demo")).toBeNull();
  });

  it("keeps the visual-aids choice optional", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ talkType: "voice_only", deliveryOverride: null });
  });

  it("shows the PDF card, sends it as a deck talk, and can remove it again", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s1" });
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    upload(/Deck as PDF/, pdf());
    expect(screen.getByTestId("pdf-card")).toHaveTextContent("deck.pdf");
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ talkType: "deck", deliveryOverride: null });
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

  it("rejects a non-media recording and a non-PDF deck in plain language", () => {
    render(<IntakeForm submit={vi.fn()} />);
    upload(/Video file/, new File(["t"], "notes.txt", { type: "text/plain" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/file type is not supported.*MP4, MOV, M4V, MKV or WebM/);
    upload(/Deck as PDF/, new File(["t"], "deck.pptx", { type: "application/octet-stream" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/must be a PDF/);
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

  describe("rubric file", () => {
    const rubricFile = () => new File(["r"], "rubric.md", { type: "text/markdown" });
    const goalBox = () => screen.getByLabelText("Goal or rubric (optional)") as HTMLTextAreaElement;
    const extractOk = (text: string) =>
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ text, chars: text.length }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );

    it("has a multi-line goal textarea whose text is sent as goal", async () => {
      const fetchMock = stubFetch();
      const onDone = vi.fn();
      render(<IntakeForm onDone={onDone} />);
      expect(goalBox().tagName).toBe("TEXTAREA");
      upload(/Video file/, video());
      fireEvent.change(goalBox(), { target: { value: "Line one\nLine two" } });
      fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
      await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
      expect((fetchMock.mock.calls[0][1].body as FormData).get("goal")).toBe("Line one\nLine two");
    });

    it("labels the file input and accepts .txt, .md and .pdf", () => {
      render(<IntakeForm submit={vi.fn()} />);
      const input = screen.getByLabelText("Attach a rubric file (optional)") as HTMLInputElement;
      expect(input.type).toBe("file");
      expect(input.accept).toBe(".txt,.md,.pdf");
    });

    it("fills the empty textarea with the extracted text", async () => {
      const fetchMock = extractOk("Be clear\nBe brief");
      vi.stubGlobal("fetch", fetchMock);
      render(<IntakeForm submit={vi.fn()} />);
      upload("Attach a rubric file (optional)", rubricFile());
      await waitFor(() => expect(goalBox().value).toBe("Be clear\nBe brief"));
      expect(String(fetchMock.mock.calls[0][0])).toContain("/criteria/extract");
      expect((fetchMock.mock.calls[0][1].body as FormData).get("file")).toBeInstanceOf(File);
      expect(screen.getByText("Rubric text added. You can edit it.")).toHaveAttribute("aria-live", "polite");
    });

    it("shows the reading status and disables the input while it runs", async () => {
      let release!: (r: Response) => void;
      vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((res) => (release = res))));
      render(<IntakeForm submit={vi.fn()} />);
      upload("Attach a rubric file (optional)", rubricFile());
      expect(await screen.findByText("Reading the file…")).toBeInTheDocument();
      expect(screen.getByLabelText("Attach a rubric file (optional)")).toBeDisabled();
      release(new Response(JSON.stringify({ text: "T", chars: 1 }), { status: 200 }));
      await waitFor(() => expect(goalBox().value).toBe("T"));
      expect(screen.getByLabelText("Attach a rubric file (optional)")).not.toBeDisabled();
    });

    it("shows the error message and keeps the goal when extraction fails", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "No readable text." }), { status: 422 })),
      );
      render(<IntakeForm submit={vi.fn()} />);
      fireEvent.change(goalBox(), { target: { value: "My goal" } });
      upload("Attach a rubric file (optional)", rubricFile());
      expect(await screen.findByText("No readable text.")).toBeInTheDocument();
      expect(goalBox().value).toBe("My goal");
    });

    it("replaces existing text only after the user confirms", async () => {
      vi.stubGlobal("fetch", extractOk("From file"));
      const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
      render(<IntakeForm submit={vi.fn()} />);
      fireEvent.change(goalBox(), { target: { value: "My goal" } });
      upload("Attach a rubric file (optional)", rubricFile());
      await waitFor(() => expect(goalBox().value).toBe("From file"));
      expect(confirm).toHaveBeenCalledTimes(1);
      confirm.mockRestore();
    });

    it("keeps existing text when the user declines the replace", async () => {
      vi.stubGlobal("fetch", extractOk("From file"));
      const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
      render(<IntakeForm submit={vi.fn()} />);
      fireEvent.change(goalBox(), { target: { value: "My goal" } });
      upload("Attach a rubric file (optional)", rubricFile());
      await waitFor(() => expect(screen.getByText("Kept your current text.")).toBeInTheDocument());
      expect(goalBox().value).toBe("My goal");
      confirm.mockRestore();
    });
  });
  describe("checklist", () => {
    const draftBody = {
      available: true,
      criteria: ["Did I state the aim?", "Did I name the method?"],
      ai_tag: "AI-assisted, unvalidated",
      prompt_version: "v1",
    };
    const json = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });

    /** Routes the stubbed fetch by URL so the real draftCriteria and submitIntake both run. */
    function stubRoutes(draft: unknown = draftBody) {
      const fetchMock = vi.fn((url: string) =>
        Promise.resolve(url.includes("/api/criteria/draft") ? json(draft) : json({ session_id: "s1" })),
      );
      vi.stubGlobal("fetch", fetchMock);
      return fetchMock;
    }
    const intakeForm = (fetchMock: ReturnType<typeof vi.fn>) =>
      fetchMock.mock.calls.find((c) => String(c[0]).includes("/api/intake"))![1].body as FormData;

    async function draftIt() {
      fireEvent.change(screen.getByLabelText("Goal or rubric (optional)"), { target: { value: "Explain the method" } });
      fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
      await screen.findByLabelText("Checklist item 1");
    }
    async function submitIt(onDone: ReturnType<typeof vi.fn>) {
      fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
      await waitFor(() => expect(onDone).toHaveBeenCalledWith("s1"));
    }

    it("disables Suggest checklist while the goal is empty", () => {
      render(<IntakeForm submit={vi.fn()} />);
      expect(screen.getByRole("button", { name: "Suggest checklist" })).toBeDisabled();
    });

    it("sends no approved_criteria when a draft was never approved", async () => {
      const fetchMock = stubRoutes();
      const onDone = vi.fn();
      render(<IntakeForm onDone={onDone} />);
      upload(/Video file/, video());
      await draftIt();
      expect(screen.getByText("AI-assisted, unvalidated")).toBeInTheDocument();
      expect(screen.getByTestId("criteria-state")).toHaveTextContent(/Not approved/);
      await submitIt(onDone);
      expect(intakeForm(fetchMock).has("approved_criteria")).toBe(false);
    });

    it("sends no approved_criteria when the checklist is skipped", async () => {
      const fetchMock = stubRoutes();
      const onDone = vi.fn();
      render(<IntakeForm onDone={onDone} />);
      upload(/Video file/, video());
      await submitIt(onDone);
      expect(intakeForm(fetchMock).has("approved_criteria")).toBe(false);
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/api/criteria/draft"))).toBe(false);
    });

    it("sends exactly the approved trimmed list as JSON", async () => {
      const fetchMock = stubRoutes();
      const onDone = vi.fn();
      render(<IntakeForm onDone={onDone} />);
      upload(/Video file/, video());
      await draftIt();
      fireEvent.change(screen.getByLabelText("Checklist item 2"), { target: { value: "  Did I name my method?  " } });
      fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
      expect(screen.getByTestId("criteria-state")).toHaveTextContent(/^Approved\./);
      await submitIt(onDone);
      expect(JSON.parse(intakeForm(fetchMock).get("approved_criteria") as string)).toEqual([
        "Did I state the aim?",
        "Did I name my method?",
      ]);
    });

    it.each(["edit", "add", "delete"])("clears the approval after a later %s", async (action) => {
      const fetchMock = stubRoutes();
      const onDone = vi.fn();
      render(<IntakeForm onDone={onDone} />);
      upload(/Video file/, video());
      await draftIt();
      fireEvent.click(screen.getByRole("button", { name: "Approve checklist" }));
      if (action === "edit") fireEvent.change(screen.getByLabelText("Checklist item 1"), { target: { value: "Changed" } });
      if (action === "add") fireEvent.click(screen.getByRole("button", { name: "Add item" }));
      if (action === "delete") fireEvent.click(screen.getByRole("button", { name: "Delete checklist item 1" }));
      expect(screen.getByTestId("criteria-state")).toHaveTextContent(/Not approved/);
      await submitIt(onDone);
      expect(intakeForm(fetchMock).has("approved_criteria")).toBe(false);
    });

    it("never calls the draft route in Metrics-Only mode and explains why", () => {
      const fetchMock = stubRoutes();
      render(<IntakeForm submit={vi.fn()} metricsOnly />);
      expect(screen.getByTestId("criteria-metrics-only")).toHaveTextContent(/optional AI service/);
      expect(screen.queryByRole("button", { name: "Suggest checklist" })).toBeNull();
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("shows the server message when the route is unavailable", async () => {
      stubRoutes({
        available: false,
        reason: "no_key",
        message: "Checklist drafting needs the optional AI service, which is not set up.",
        criteria: [],
        ai_tag: "AI-assisted, unvalidated",
      });
      render(<IntakeForm submit={vi.fn()} />);
      fireEvent.change(screen.getByLabelText("Goal or rubric (optional)"), { target: { value: "A goal" } });
      fireEvent.click(screen.getByRole("button", { name: "Suggest checklist" }));
      expect(await screen.findByTestId("criteria-unavailable")).toHaveTextContent(
        "Checklist drafting needs the optional AI service, which is not set up.",
      );
      expect(screen.queryByRole("button", { name: "Approve checklist" })).toBeNull();
    });
  });
});

describe("IntakeForm review fixes (#316)", () => {
  it("refuses an audio-only recording before upload and says why", () => {
    const submit = vi.fn();
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, new File(["a"], "talk.m4a", { type: "audio/mp4" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/Audio-only recordings are not supported yet/);
    expect(screen.queryByTestId("video-card")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    expect(submit).not.toHaveBeenCalled();
  });

  it("refuses a WAV even when the browser gives no type", () => {
    render(<IntakeForm submit={vi.fn()} />);
    upload(/Video file/, new File(["a"], "talk.wav", { type: "" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/Audio-only/);
  });

  it("accepts an M4V video the server also accepts", () => {
    render(<IntakeForm submit={vi.fn()} />);
    upload(/Video file/, new File(["v"], "talk.M4V", { type: "" }));
    expect(screen.getByTestId("video-card")).toHaveTextContent("talk.M4V");
  });

  it("offers only the server video types in the picker", () => {
    render(<IntakeForm submit={vi.fn()} />);
    const accept = (screen.getByLabelText(/Video file/) as HTMLInputElement).accept;
    expect(accept).toContain(".m4v");
    expect(accept).not.toMatch(/audio|m4a|wav/);
  });

  it("shows the server reason for a 422, such as a goal that is too long", async () => {
    const submit = vi.fn().mockRejectedValue(new ApiError("Request failed", 422, "The goal or rubric is too long."));
    render(<IntakeForm submit={submit} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The goal or rubric is too long. Nothing was analysed.");
  });

  it("sends keepMedia only when asked to", async () => {
    const submit = vi.fn().mockResolvedValue({ session_id: "s" });
    const { unmount } = render(<IntakeForm submit={submit} keepMedia />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0][0]).toMatchObject({ keepMedia: true });
    unmount();

    const submit2 = vi.fn().mockResolvedValue({ session_id: "s" });
    render(<IntakeForm submit={submit2} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(submit2).toHaveBeenCalled());
    expect(submit2.mock.calls[0][0].keepMedia).toBeFalsy();
  });

  it("calls onUploaded only after a successful upload", async () => {
    const onUploaded = vi.fn();
    const failing = vi.fn().mockRejectedValue(new ApiError("x", 500));
    const { unmount } = render(<IntakeForm submit={failing} onUploaded={onUploaded} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await screen.findByRole("alert");
    expect(onUploaded).not.toHaveBeenCalled();
    unmount();

    render(<IntakeForm submit={vi.fn().mockResolvedValue({ session_id: "s" })} onUploaded={onUploaded} />);
    upload(/Video file/, video());
    fireEvent.click(screen.getByRole("button", { name: /analyse/i }));
    await waitFor(() => expect(onUploaded).toHaveBeenCalledTimes(1));
  });
});
