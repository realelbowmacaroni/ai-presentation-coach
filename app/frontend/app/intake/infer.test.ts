import { describe, expect, it } from "vitest";
import { formatBytes, inferTalkType, profileIncludes } from "./infer";

describe("infer helpers", () => {
  it("infers the talk type from the PDF", () => {
    expect(inferTalkType(null)).toBe("voice_only");
    expect(inferTalkType(new File(["p"], "d.pdf", { type: "application/pdf" }))).toBe("deck");
  });

  it("formats file sizes", () => {
    expect(formatBytes(500)).toBe("500 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(214 * 1024 * 1024)).toBe("214 MB");
    expect(formatBytes(-1)).toBe("");
  });

  it("lists slide measures only when a PDF is attached", () => {
    expect(profileIncludes(false)).toContain("No slide measures: no PDF attached");
    expect(profileIncludes(true).some((l) => l.startsWith("Slides:"))).toBe(true);
    expect(profileIncludes(true)).not.toContain("No slide measures: no PDF attached");
  });
});
