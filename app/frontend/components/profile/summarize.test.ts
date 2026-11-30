import { describe, expect, it } from "vitest";
import { summarize, type ProfileEvent } from "./summarize";

function ev(metric: string, i: number, value: Record<string, unknown>): ProfileEvent {
  return {
    id: `${metric}-${i}`,
    metric,
    t_start: i * 30,
    t_end: i * 30 + 30,
    value,
    evidence_tier: "E3",
    measurement_status: "M2",
    display: "show",
    caveat_key: null,
  } as unknown as ProfileEvent;
}

const text = (metric: string, events: ProfileEvent[]) =>
  summarize(events, 60).find((s) => s.metric === metric)!.text;

describe("summarize window counts", () => {
  it("pace with one window drops the slowest/fastest comparison", () => {
    const t = text("S1", [ev("S1", 0, { wpm: 134.8 })]);
    expect(t).toBe("Your pace averaged 134.8 words per minute; the talk was too short to compare parts of it.");
    expect(t).not.toMatch(/slowest|fastest|windows/i);
  });

  it("pace with two windows keeps the comparison and plural", () => {
    const t = text("S1", [ev("S1", 0, { wpm: 120 }), ev("S1", 1, { wpm: 140 })]);
    expect(t).toContain("across 2 windows");
    expect(t).toContain("Slowest window: 120 at 0:00; fastest: 140 at 0:30.");
  });

  it("pitch says 1 window vs N windows", () => {
    expect(text("S4", [ev("S4", 0, { sd_semitones: 2 })])).toContain("across 1 window.");
    expect(text("S4", [ev("S4", 0, { sd_semitones: 2 }), ev("S4", 1, { sd_semitones: 3 })])).toContain("across 2 windows.");
  });
});
