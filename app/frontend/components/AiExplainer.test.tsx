import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AiExplainer from "./AiExplainer";

afterEach(() => vi.unstubAllGlobals());

const info = {
  title: "What the AI does",
  lines: ["It writes notes.", "It drafts a checklist.", "Without a key nothing is sent."],
  provider: "gemini",
  provider_label: "Google Gemini",
  provider_line: "Your key is used only for Google Gemini.",
  key_set: true,
};

describe("AiExplainer", () => {
  it("renders the title, the lines as a list and the provider line", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(info), { status: 200 })));
    render(<AiExplainer />);
    expect(await screen.findByRole("heading", { name: "What the AI does" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(info.lines);
    expect(screen.getByText(info.provider_line)).toBeInTheDocument();
  });

  it("renders nothing when the fetch fails", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new Error("offline"));
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<AiExplainer />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 0));
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing on an HTTP error or a malformed body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 500 }));
    vi.stubGlobal("fetch", fetchMock);
    const first = render(<AiExplainer />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 0));
    expect(first.container).toBeEmptyDOMElement();
    first.unmount();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ nope: 1 }), { status: 200 })));
    const second = render(<AiExplainer />);
    await new Promise((r) => setTimeout(r, 10));
    expect(second.container).toBeEmptyDOMElement();
  });
});
