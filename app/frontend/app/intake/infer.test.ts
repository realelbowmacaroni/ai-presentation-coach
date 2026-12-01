import { describe, expect, it } from "vitest";
import { formatBytes, inferTalkType, isAudioOnly, isMedia, profileIncludes } from "./infer";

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

  it("accepts exactly the server video types (#316)", () => {
    const f = (name: string, type = "") => new File(["x"], name, { type });
    for (const name of ["a.mp4", "a.MOV", "a.m4v", "a.mkv", "a.webm"]) expect(isMedia(f(name))).toBe(true);
    for (const name of ["a.m4a", "a.wav", "a.mp3", "a.txt"]) expect(isMedia(f(name))).toBe(false);
    expect(isMedia(f("clip", "video/mp4"))).toBe(false); // the server checks the name
  });

  it("recognises audio-only files", () => {
    expect(isAudioOnly(new File(["x"], "a.m4a", { type: "audio/mp4" }))).toBe(true);
    expect(isAudioOnly(new File(["x"], "a.wav"))).toBe(true);
    expect(isAudioOnly(new File(["x"], "a.mp4", { type: "video/mp4" }))).toBe(false);
  });
});
