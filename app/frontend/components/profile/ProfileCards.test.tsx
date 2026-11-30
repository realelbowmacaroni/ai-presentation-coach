import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ProfileCards from "./ProfileCards";
import type { ProfileEvent } from "./summarize";
import fixture from "./fixtures/real1-report.json";

const events = fixture.events as unknown as ProfileEvent[];

/** Real caveat copy read from the shared config, so the test never invents wording. */
function loadCaveats(): Record<string, string> {
  const yaml = readFileSync(resolve(process.cwd(), "../config/thresholds.yaml"), "utf8");
  const block = yaml.slice(yaml.indexOf("\ncaveats:"));
  const out: Record<string, string> = {};
  for (const m of block.matchAll(/^ {2}(\w+): "(.*)"$/gm)) out[m[1]] = m[2];
  return out;
}
const caveats = loadCaveats();

// Same banned-wording pattern the backend LLM validator uses.
const BANNED =
  /\b(good|bad|poor|excellent|terrible|weak|ideal|optimal)\b|too (fast|slow)|aim for|should speak at/i;

describe("ProfileCards", () => {
  it("loads real caveat copy", () => {
    expect(Object.keys(caveats).length).toBeGreaterThan(3);
  });

  it("shows plain-language tier labels with the code kept", () => {
    const { container } = render(<ProfileCards events={events} caveats={caveats} />);
    const tiers = Array.from(container.querySelectorAll("abbr.badge:not([data-testid])")).map((a) => a.textContent ?? "");
    expect(tiers.length).toBeGreaterThan(0);
    for (const t of tiers) expect(t).toMatch(/ · E[1-4]$/);
  });

  it("shows an M2 badge on every card", () => {
    const { container } = render(<ProfileCards events={events} caveats={caveats} durationS={216.72} />);
    const cards = container.querySelectorAll("article");
    expect(cards.length).toBeGreaterThanOrEqual(4);
    for (const card of Array.from(cards)) {
      expect(within(card as HTMLElement).getByTestId("status-badge")).toHaveTextContent("Not yet checked against human raters");
      expect(within(card as HTMLElement).getByTestId("status-badge")).toHaveTextContent("M2");
    }
  });

  it("shows tier badges with tooltips and the section 3.7 closing line on every card", () => {
    const { container } = render(<ProfileCards events={events} caveats={caveats} />);
    for (const card of Array.from(container.querySelectorAll("article"))) {
      expect(card.textContent).toMatch(/is your call./);
      const tier = card.querySelector("abbr.badge:not([data-testid])");
      expect(tier).not.toBeNull();
      expect(tier?.getAttribute("title") ?? "").toMatch(/\.$/);
      expect(tier?.getAttribute("title") ?? "").not.toMatch(/correlational/i);
    }
  });

  it("shows the closing line once: not again when the caveat already ends with it", () => {
    const own = "Context here. Whether it matters for your audience is your call.";
    const e = [events.find((x) => x.metric === "S1")!];
    const key = (e[0] as unknown as { caveat_key: string }).caveat_key;
    const { container } = render(<ProfileCards events={e} caveats={{ [key]: own }} />);
    expect(container.textContent?.match(/is your call/g)).toHaveLength(1);
    const { container: c2 } = render(<ProfileCards events={e} caveats={{ [key]: "Context only." }} />);
    expect(c2.textContent?.match(/is your call/g)).toHaveLength(1);
  });

  it("uses sub-headings when group labels are given, so headings do not repeat", () => {
    render(<ProfileCards events={events} groupLabels={{ measured: "Measured on your slides", experimental: "Other" }} />);
    expect(screen.getByRole("heading", { level: 3, name: "Measured on your slides" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: "Measured" })).toBeNull();
  });

  it("renders the API-supplied caveat text for each card", () => {
    render(<ProfileCards events={events} caveats={caveats} />);
    expect(screen.getByText(caveats.wpm_no_target)).toBeInTheDocument();
  });

  it("test_no_good_bad_poor_or_targets", () => {
    const { container } = render(<ProfileCards events={events} caveats={caveats} durationS={216.72} />);
    expect(container.textContent).not.toMatch(BANNED);
    expect(container.textContent).not.toMatch(/\baim\b/i);
  });

  it("has no overall score or grade element", () => {
    const { container } = render(<ProfileCards events={events} caveats={caveats} />);
    expect(container.textContent).not.toMatch(/\b(overall|score|grade|rating)\b/i);
  });

  it("never renders shadow ratings", () => {
    const withShadow = events.map((e) => ({ ...e, shadow_ratings: [{ area: "introduction", score: 3 }] }));
    const { container } = render(<ProfileCards events={withShadow as ProfileEvent[]} caveats={caveats} />);
    expect(container.textContent).not.toMatch(/shadow|introduction/i);
  });

  it("renders nothing misleading for zero events and omits M3 events", () => {
    const { rerender } = render(<ProfileCards events={[]} />);
    expect(screen.getByText(/No measurements are available/)).toBeInTheDocument();
    const m3 = [{ ...events[0], measurement_status: "M3" }] as unknown as ProfileEvent[];
    rerender(<ProfileCards events={m3} />);
    expect(screen.queryByText(/M3/)).toBeNull();
  });
});
