import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SiteNav from "./SiteNav";

let pathname = "/";
vi.mock("next/navigation", () => ({ usePathname: () => pathname }));

describe("SiteNav", () => {
  beforeEach(() => {
    pathname = "/";
  });

  it("renders the nav landmark with all links", () => {
    render(<SiteNav />);
    expect(screen.getByRole("navigation", { name: "Site" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Presentation Coach" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Upload a talk" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/consent\/?$/),
    );
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/settings\/?$/),
    );
  });

  it("marks the current page, tolerating a trailing slash", () => {
    pathname = "/settings/";
    render(<SiteNav />);
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("marks Home on the root path", () => {
    render(<SiteNav />);
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  });
});
