import { render, screen } from "@testing-library/react";
import Home from "./page";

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
    expect(screen.getByRole("link", { name: /start a practice talk/i })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/consent/),
    );
    expect(screen.getByText(/no overall score/i)).toBeInTheDocument();
    const report = await screen.findByRole("link", { name: /talk with slides/i });
    expect(report).toHaveAttribute("href", expect.stringMatching(/session=abc$/));
    expect(await screen.findByText("On")).toBeInTheDocument();
  });

  it("explains M2 status in the badge legend", () => {
    render(<Home />);
    expect(screen.getByText("M2: implemented, not yet validated.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Badges in your report" })).toBeInTheDocument();
  });

  it("links to settings", () => {
    render(<Home />);
    expect(screen.getByRole("link", { name: /settings/i })).toHaveAttribute(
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
