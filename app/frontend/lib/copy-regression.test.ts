import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// The body-movement library sends usage statistics in every mode (#259), so
// copy must never claim that nothing leaves the machine.
const OLD = /nothing is sent to any outside service/i;
const files = [
  join(__dirname, "api.ts"),
  join(__dirname, "..", "app", "report", "page.tsx"),
  join(__dirname, "..", "app", "settings", "SettingsPanel.tsx"),
  join(__dirname, "..", "..", "config", "thresholds.yaml"),
];

describe("Metrics-Only copy", () => {
  it.each(files)("does not bring back the old no-egress claim: %s", (f) => {
    expect(readFileSync(f, "utf8")).not.toMatch(OLD);
  });

  it("thresholds.yaml keeps the MediaPipe disclosure", () => {
    expect(readFileSync(files[3], "utf8")).toContain("sends Google usage statistics");
  });
});
