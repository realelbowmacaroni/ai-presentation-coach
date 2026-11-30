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
});
