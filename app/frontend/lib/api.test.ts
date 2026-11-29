import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getReport, parseReport } from "./api";

const base = {
  session_id: "s1",
  pipeline_version: "0.1.0",
  config_hash: "sha256:x",
  talk_type: "deck",
  context: "class",
  duration_s: 10,
  metrics: {},
  observations: [],
  not_assessed: [],
  errors: [],
};

afterEach(() => vi.unstubAllGlobals());

describe("parseReport", () => {
  it("accepts overall_score null", () => {
    expect(parseReport({ ...base, overall_score: null, events: [] }).overall_score).toBeNull();
  });

  it.each([0, 87, "A", undefined])("rejects overall_score %s", (score) => {
    expect(() => parseReport({ ...base, overall_score: score, events: [] })).toThrow(ApiError);
  });

  it("strips shadow ratings and M3 events", () => {
    const r = parseReport({
      ...base,
      overall_score: null,
      shadow_ratings: [{ area: "introduction", score: 3 }],
      events: [
        { id: "a", measurement_status: "M2" },
        { id: "b", measurement_status: "M3" },
      ],
    });
    expect(r.events.map((e) => e.id)).toEqual(["a"]);
    expect("shadow_ratings" in r).toBe(false);
  });
});

describe("getReport", () => {
  it("rejects a fetched payload with a non-null overall_score", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...base, overall_score: 80, events: [] }) }),
    );
    await expect(getReport("s1")).rejects.toThrow(/overall_score/);
  });
});
