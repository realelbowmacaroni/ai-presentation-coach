import { render, screen } from "@testing-library/react";
import Home from "./page";

describe("Home", () => {
  it("links Start to consent and Settings to settings", () => {
    render(<Home />);
    // next/link adds the trailing slash only at build time (trailingSlash
    // config); in jsdom the href is rendered as authored minus the slash.
    expect(screen.getByRole("link", { name: "Start" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/consent\/?$/),
    );
    expect(screen.getByRole("link", { name: /^Settings/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/settings\/?$/),
    );
  });

  it("explains M2 status and states there is no overall score", () => {
    render(<Home />);
    expect(
      screen.getByText("M2: implemented, not yet validated."),
    ).toBeInTheDocument();
    expect(screen.getByText(/no overall\s+score/i)).toBeInTheDocument();
  });
});
