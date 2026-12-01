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

describe("summarize count plurals", () => {
  const headline = (metric: string, events: ProfileEvent[]) =>
    summarize(events, 60).find((s) => s.metric === metric)!.headline;

  it("filler words", () => {
    const one = [ev("S3", 0, { word: "um" })];
    expect(headline("S3", one)).toMatch(/^1 filler word,/);
    expect(text("S3", one)).toContain("1 filler word was counted");
    const two = [...one, ev("S3", 1, { word: "uh" })];
    expect(headline("S3", two)).toMatch(/^2 filler words,/);
    expect(text("S3", two)).toContain("2 filler words were counted");
  });

  it("pauses", () => {
    expect(headline("S2", [ev("S2", 0, { pause_s: 1.2 })])).toBe("1 pause");
    expect(text("S2", [ev("S2", 0, { pause_s: 1.2 })])).toContain("1 pause was detected");
    expect(headline("S2", [ev("S2", 0, { pause_s: 1 }), ev("S2", 1, { pause_s: 2 })])).toBe("2 pauses");
  });

  it("five-second bins", () => {
    expect(text("B1", [ev("B1", 0, { energy: 0.5 })])).toContain("across 1 five-second bin,");
    expect(text("B1", [ev("B1", 0, { energy: 0.5 }), ev("B1", 1, { energy: 0.7 })])).toContain("across 2 five-second bins,");
  });
});

describe("summarize null values", () => {
  const b3 = (v: Record<string, unknown>) => summarize([ev("B3", 0, { kind: "summary", ...v })], 60)[0];

  it("says Not measured with the reason instead of a dash", () => {
    const s = b3({ facing_share: null, no_face_share: 1 });
    expect(s.headline).toBe("Not measured");
    expect(s.text).toMatch(/^No face was found in the sampled frames\./);
    expect(`${s.headline} ${s.text}`).not.toContain("–");
  });

  it("still reports a real value", () => {
    expect(b3({ facing_share: 0.74, no_face_share: 0.1 }).headline).toBe("74% of the time facing the camera");
  });

  it("covers other metrics with a missing value", () => {
    const s5 = summarize([ev("S5", 0, { kind: "summary" })], 60)[0];
    expect(s5.headline).toBe("Not measured");
    expect(s5.text).not.toContain("–");
  });
});

describe("illustrative-gesture band wording", () => {
  it("reads as plain words, not 'some band'", () => {
    const s = summarize([ev("B2", 0, { kind: "summary", band: "some", segments_checked: 6, segment_s: 10 })], 60).find(
      (x) => x.metric === "B2",
    )!;
    expect(s.headline).toBe("Some of the checked clips show illustrating gestures");
    expect(s.headline).not.toMatch(/band/);
  });
});

describe("summarize static PDF slides, zero fillers and unknown metrics (#322, UI-LEG)", () => {
  it("reports 0 filler words when only the S3 summary row exists", () => {
    const [s] = summarize([ev("S3", 0, { kind: "summary", count: 0, by_word: {} })], 60);
    expect(s.headline).toMatch(/^0 filler words/);
    expect(s.text).toBe("No filler words were counted.");
  });

  it("summarizes D1a clutter and D1c contrast with plain names and units, not timed events", () => {
    const d1a = [
      ev("D1a", 0, { slide: 1, words: 40, elements_total: 6, text_area_share: 0.3 }),
      ev("D1a", 1, { slide: 2, words: 60, elements_total: 8, text_area_share: 0.5 }),
    ];
    const d1c = [
      ev("D1c", 0, { slide: 1, spans_measured: 4, min_ratio: 5.2, min_font_pt: 14, share_chars_below: 0 }),
      ev("D1c", 1, { slide: 2, spans_measured: 3, min_ratio: 3.1, min_font_pt: 11, share_chars_below: 0.2 }),
    ];
    const [clutter, contrast] = summarize([...d1a, ...d1c], 60);
    expect(clutter.title).toBe("Slide clutter");
    expect(clutter.headline).toBe("7 elements per slide (mean)");
    expect(clutter.text).toContain("50 words per slide");
    expect(clutter.text).not.toMatch(/timed event/i);
    expect(contrast.title).toBe("Slide contrast");
    expect(contrast.headline).toBe("3.1:1 lowest contrast ratio");
    expect(contrast.text).toContain("11 pt");
    expect(contrast.text).not.toMatch(/timed event/i);
  });

  it("marks D1c as Not measured when no text spans were found", () => {
    const [contrast] = summarize([ev("D1c", 0, { slide: 1, spans_measured: 0, min_ratio: null })], 60);
    expect(contrast.headline).toBe("Not measured");
  });

  it("never exposes a bare unknown metric ID as a card title", () => {
    const [u] = summarize([ev("X9", 0, {})], 60, { metric_names: {}, unnamed_measure: "Other measurement" });
    expect(u.title).toBe("Other measurement");
  });
});
