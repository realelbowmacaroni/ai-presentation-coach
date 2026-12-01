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

describe("parsePayload checklist", () => {
  const labels = { heading: "Your checklist", observed: "Observed", not_observed: "Not clearly observed" };
  const item = { criterion: "States the main point early.", met: true, claim_timestamps: [4, 12.5] };
  const good = { ...base, ai_tag: "AI-written, unvalidated", checklist: [item], checklist_labels: labels };

  it("keeps a well-formed checklist and its labels", () => {
    const p = parsePayload(good);
    expect(p.checklist).toEqual([item]);
    expect(p.checklist_labels).toEqual(labels);
  });

  it("drops the checklist when ai_tag is missing or wrong", () => {
    for (const ai_tag of [undefined, null, "AI-assisted, unvalidated", ""]) {
      const p = parsePayload({ ...good, ai_tag });
      expect(p.checklist).toEqual([]);
      expect(p.checklist_labels).toBeNull();
    }
  });

  it("drops the checklist when a label is missing or empty, or labels are absent", () => {
    for (const key of Object.keys(labels)) {
      const blank = parsePayload({ ...good, checklist_labels: { ...labels, [key]: "" } });
      expect(blank.checklist).toEqual([]);
      const rest: Record<string, string> = { ...labels };
      delete rest[key];
      expect(parsePayload({ ...good, checklist_labels: rest }).checklist).toEqual([]);
    }
    const p = parsePayload({ ...good, checklist_labels: undefined });
    expect(p.checklist).toEqual([]);
    expect(p.checklist_labels).toBeNull();
  });

  it("drops malformed items and ends with no labels when none remain", () => {
    const bad = [
      { criterion: "", met: true, claim_timestamps: [] },
      { criterion: "x", met: "yes", claim_timestamps: [] },
      { criterion: "x", met: true, claim_timestamps: [-1] },
      { criterion: "x", met: true, claim_timestamps: ["3"] },
      { criterion: "x", met: true },
      null,
    ];
    const p = parsePayload({ ...good, checklist: [...bad, item] });
    expect(p.checklist).toEqual([item]);
    const none = parsePayload({ ...good, checklist: bad });
    expect(none.checklist).toEqual([]);
    expect(none.checklist_labels).toBeNull();
  });

  it("defaults to an empty checklist", () => {
    const p = parsePayload(base);
    expect(p.checklist).toEqual([]);
    expect(p.checklist_labels).toBeNull();
  });
});

describe("legend and manifest copy", () => {
  it("drops a malformed legend instead of rendering part of it", async () => {
    const { parseLegend } = await import("./payload");
    expect(parseLegend({ heading: "x" })).toBeNull();
    expect(parseLegend(null)).toBeNull();
  });

  it("turns a bare manifest key into the generic sentence, never the raw key", async () => {
    const { manifestText } = await import("./payload");
    expect(manifestText("no_pdf_track_a", { not_assessed_generic: "Something was not assessed." })).toBe(
      "Something was not assessed.",
    );
    expect(manifestText("Already a sentence.", { not_assessed_generic: "x" })).toBe("Already a sentence.");
    expect(
      manifestText("Gesture and hand movement (B1) were not assessed: not in frame (upper_body_not_present).", {
        not_assessed_generic: "x",
        reasons: { upper_body_not_present: "Your upper body wasn't reliably in the frame" },
      }),
    ).toBe("Gesture and hand movement (B1) were not assessed: not in frame.");
    expect(
      manifestText("Gesture and hand movement (B1) were not assessed. some_unknown_code.", {
        not_assessed_generic: "x",
        reasons: { generic: "This could not be measured reliably in this run" },
      }),
    ).toBe("Gesture and hand movement (B1) were not assessed. This could not be measured reliably in this run.");
  });
});
