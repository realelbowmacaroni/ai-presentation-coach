import { describe, expect, it } from "vitest";
import { parsePayload } from "./payload";

const base = { overall_score: null, events: [], observations: [], what_we_did_not_assess: [] };

describe("parsePayload caveats", () => {
  it("keeps string caveats by key", () => {
    const p = parsePayload({ ...base, caveats: { wpm_no_target: "Context." } });
    expect(p.caveats).toEqual({ wpm_no_target: "Context." });
  });

  it("tolerates a missing or malformed caveats map", () => {
    expect(parsePayload(base).caveats).toEqual({});
    expect(parsePayload({ ...base, caveats: ["x"] }).caveats).toEqual({});
    expect(parsePayload({ ...base, caveats: { a: 3, b: "ok" } }).caveats).toEqual({ b: "ok" });
  });

  it("still rejects a non-null overall_score", () => {
    expect(() => parsePayload({ ...base, overall_score: 5 })).toThrow();
  });
});
