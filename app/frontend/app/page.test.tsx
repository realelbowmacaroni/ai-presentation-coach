import { fireEvent, render, screen } from "@testing-library/react";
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

  it("links to settings", () => {
    render(<Home />);
    expect(screen.getByRole("link", { name: /change in settings/i })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/settings\/?$/),
    );
  });

  it("shows the session-only empty state after a restart", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/sessions"
          ? new Response(JSON.stringify({ sessions: [] }))
          : new Response(JSON.stringify({})),
      ),
    );
    render(<Home />);
    expect(await screen.findByText(/stay only until you close the app/i)).toBeInTheDocument();
    expect(screen.getByText(/No profiles from this session yet/)).toBeInTheDocument();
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
