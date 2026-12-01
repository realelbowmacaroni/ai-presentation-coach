import { firstSentence, splitHeadline, talkLength, toTiles } from "./tiles";
import { summarize } from "../../components/profile/summarize";
import type { ProfileEvent } from "../../components/profile";

describe("splitHeadline", () => {
  it("splits a leading number from its unit and drops trailing detail", () => {
    expect(splitHeadline("85.7 words per minute (mean)")).toEqual({ value: "85.7", unit: "words per minute" });
    expect(splitHeadline("6 filler words, 1.6 per minute")).toEqual({ value: "6", unit: "filler words" });
    expect(splitHeadline("13 pauses")).toEqual({ value: "13", unit: "pauses" });
  });

  it("handles a prefix, a negative number, a percentage and a band", () => {
    expect(splitHeadline("mean energy 1.68")).toEqual({ value: "1.68", unit: "mean energy" });
    expect(splitHeadline("SD 2.39 semitones")).toEqual({ value: "2.39", unit: "semitones" });
    expect(splitHeadline("median -24 dBFS while speaking")).toEqual({ value: "-24", unit: "dBFS while speaking" });
    expect(splitHeadline("74% of the time facing the camera").value).toBe("74%");
    expect(splitHeadline("Some of the checked clips show illustrating gestures")).toEqual({
      value: "Some",
      unit: "of the checked clips show illustrating gestures",
    });
    expect(splitHeadline("3.2:1 lowest contrast ratio")).toEqual({
      value: "3.2:1",
      unit: "lowest contrast ratio",
    });
  });

  it("keeps a headline with no number as the value", () => {
    expect(splitHeadline("not enough clear clips")).toEqual({ value: "not enough clear clips", unit: "" });
  });
});

describe("firstSentence", () => {
  it("does not split on a decimal point", () => {
    expect(firstSentence("Your pace averaged 85.7 words per minute across 7 windows. Slowest: 72.")).toBe(
      "Your pace averaged 85.7 words per minute across 7 windows.",
    );
  });
});

describe("talkLength", () => {
  it("formats the latest event end as m:ss", () => {
    expect(talkLength([{ t_end: 30 }, { t_end: 220.4 }])).toBe("3:40");
    expect(talkLength([])).toBeNull();
  });
});

describe("toTiles", () => {
  const ev = (over: Partial<ProfileEvent>): ProfileEvent =>
    ({
      id: "x", metric: "S1", t_start: 0, t_end: 30, value: {}, evidence_tier: "E4",
      measurement_status: "M2", display: "measured", caveat_key: null, ...over,
    }) as ProfileEvent;

  it("makes one tile per metric with values taken from the summary headline", () => {
    const events = [
      ev({ id: "a", value: { kind: "window", wpm: 100 } }),
      ev({ id: "b", t_start: 30, t_end: 60, value: { kind: "window", wpm: 120 } }),
      ev({ id: "c", metric: "S2", t_start: 5, t_end: 6, value: { pause_s: 1 } }),
      ev({ id: "d", metric: "B1", evidence_tier: "E2", display: "experimental", value: { energy: 0.5 } }),
    ];
    const tiles = toTiles(summarize(events, 60));
    expect(tiles.map((t) => t.metric)).toEqual(["S1", "S2", "B1"]);
    expect(tiles[0]).toMatchObject({ label: "Speaking pace", value: "110", unit: "words per minute", tier: "E4", status: "M2" });
    expect(tiles[1]).toMatchObject({ value: "1", unit: "pause" });
    expect(tiles[2]).toMatchObject({ value: "0.5", experimental: true });
    for (const t of tiles) expect(t.sub.length).toBeGreaterThan(0);
  });
});

describe("toTiles with a null value", () => {
  it("shows Not measured and the reason, not a dash", () => {
    const e = {
      id: "B3-0", metric: "B3", t_start: 0, t_end: 60,
      value: { kind: "summary", facing_share: null, no_face_share: 1 },
      evidence_tier: "E4", measurement_status: "M2", display: "experimental", caveat_key: null,
    } as unknown as ProfileEvent;
    const [t] = toTiles(summarize([e], 60));
    expect(t.value).toBe("Not measured");
    expect(t.unit).toBe("");
    expect(t.sub).toBe("No face was found in the sampled frames.");
  });
});
