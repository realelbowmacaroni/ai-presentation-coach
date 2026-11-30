import { describe, expect, it } from "vitest";
import { summarize } from "./summarize";
import type { ProfileEvent } from "./summarize";

const filler = (t: number, word = "um"): ProfileEvent =>
  ({
    id: `S3-${t}`, metric: "S3", t_start: t, t_end: t + 0.3, value: { word },
    evidence_tier: "E4", measurement_status: "M2", display: "measured", caveat_key: "filler_experimental",
  }) as unknown as ProfileEvent;

describe("summarize S3 wording", () => {
  it("uses the singular for a count of one", () => {
    const s = summarize([filler(1)], 60).find((x) => x.metric === "S3")!;
    expect(s.headline).toMatch(/^1 filler word\b(?!s)/);
    expect(s.text).toMatch(/^1 filler word was counted/);
  });
  it("uses the plural otherwise", () => {
    const s = summarize([filler(1), filler(5, "uh")], 60).find((x) => x.metric === "S3")!;
    expect(s.headline).toMatch(/^2 filler words/);
    expect(s.text).toMatch(/^2 filler words were counted/);
  });
});
