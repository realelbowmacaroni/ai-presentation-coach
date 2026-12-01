import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { peekPendingUpload, setPendingUpload } from "../lib/pendingUpload";
import Home from "./page";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

describe("Home", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/sessions"
          ? new Response(JSON.stringify({ sessions: ["abc"] }))
          : url === "/api/settings"
            ? new Response(JSON.stringify({ metrics_only: true }))
            : new Response(JSON.stringify({ talk_type: "deck" })),
      ),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("has a start button, says there is no overall score, and lists past reports", async () => {
    render(<Home />);
    expect(screen.getByRole("heading", { name: /ready when you are/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /choose a recording/i })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/consent/),
    );
    expect(screen.getByText(/no overall score/i)).toBeInTheDocument();
    const report = await screen.findByRole("link", { name: /talk with slides/i });
    expect(report).toHaveAttribute("href", expect.stringMatching(/session=abc$/));
    expect(await screen.findByText("On")).toBeInTheDocument();
  });

  it("offers the bundled sample profile with figures from the sample", () => {
    render(<Home />);
    expect(screen.getByRole("heading", { name: "New here?" })).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: /open the sample profile/i });
    for (const l of links) {
      expect(l).toHaveAttribute("href", expect.stringMatching(/^\/report\/?\?sample=1$/));
    }
    expect(screen.getByText(/Sample · not a real result/)).toBeInTheDocument();
    expect(screen.getByText("wpm")).toBeInTheDocument();
  });

  it("carries a dropped recording to the upload form after consent", () => {
    setPendingUpload(null);
    render(<Home />);
    const zone = screen.getByRole("link", { name: /choose a recording/i });
    const file = new File(["x"], "talk.mp4", { type: "video/mp4" });
    fireEvent.drop(zone, { dataTransfer: { files: [file] } });
    expect(peekPendingUpload()).toBe(file);
    expect(push).toHaveBeenCalledWith("/consent/");
  });

  it("forgets an earlier drop that never went through consent (#316)", () => {
    setPendingUpload(new File(["x"], "old.mp4", { type: "video/mp4" }));
    render(<Home />);
    expect(peekPendingUpload()).toBeNull();
  });

  it("lists only the video types the server accepts", () => {
    render(<Home />);
    expect(document.body.textContent).toContain("MP4, MOV, M4V, MKV or WebM");
    expect(document.body.textContent).not.toMatch(/M4A|WAV/);
  });

  it("links to settings", () => {
    render(<Home />);
    expect(screen.getByRole("link", { name: /change in settings/i })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/settings\/?$/),
    );
  });

  it("shows no profiles card when this session has none (as in the mockup)", async () => {
    const sessions = vi.fn(async () => new Response(JSON.stringify({ sessions: [] })));
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/sessions" ? sessions() : new Response(JSON.stringify({})),
      ),
    );
    render(<Home />);
    await waitFor(() => expect(sessions).toHaveBeenCalled());
    expect(screen.queryByRole("heading", { name: /your profiles/i })).not.toBeInTheDocument();
  });

  it("shows Berny's note and the drag hint while a file is over the drop zone", () => {
    render(<Home />);
    expect(screen.getByRole("button", { name: /another note from berny/i })).toBeInTheDocument();
    expect(screen.getByText(/I measure on this computer/)).toBeInTheDocument();
    const zone = screen.getByRole("link", { name: /choose a recording/i });
    fireEvent.dragEnter(zone);
    expect(screen.getByText("Drop it here and I'll take a look.")).toBeInTheDocument();
    fireEvent.dragLeave(zone, { relatedTarget: document.body });
    expect(screen.queryByText("Drop it here and I'll take a look.")).not.toBeInTheDocument();
  });

  it("lists current-session reports by label with the keep-a-copy note", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/sessions"
          ? new Response(JSON.stringify({ sessions: ["s-new", "s-old"] }))
          : url === "/api/settings"
            ? new Response(JSON.stringify({}))
            : new Response(JSON.stringify({ talk_type: "voice_only" })),
      ),
    );
    render(<Home />);
    const first = await screen.findByRole("link", { name: "Talk without slides (1)" });
    expect(first).toHaveAttribute("href", expect.stringMatching(/^\/report\/?\?session=s-new$/));
    expect(screen.getByRole("link", { name: "Talk without slides (2)" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/report\/?\?session=s-old$/),
    );
    expect(screen.queryByText("s-new")).not.toBeInTheDocument();
    expect(screen.getByText(/These stay only until you close the app/)).toBeInTheDocument();
  });

  it("says the recording is kept on this computer, never 'until you delete'", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/sessions"
          ? new Response(JSON.stringify({ sessions: [] }))
          : url === "/api/settings"
            ? new Response(JSON.stringify({ keep_media_default: true }))
            : new Response(JSON.stringify({})),
      ),
    );
    const { container } = render(<Home />);
    expect(await screen.findByText("Kept on this computer")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/until you delete/i);
  });
});
