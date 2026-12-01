import { readFileSync } from "node:fs";
import { render, screen, within } from "@testing-library/react";
import ReportView from "./ReportView";
import { parsePayload } from "./payload";

const base = {
  session_id: "s1",
  pipeline_version: "0.1.0",
  config_hash: "sha256:abc",
  talk_type: "deck",
  context: "class",
  overall_score: null,
  observations: [],
  ai_tag: null,
  what_we_did_not_assess: ["Words per slide were not assessed."],
};

const ev = (id: string, metric: string, t0: number, t1: number, value: Record<string, unknown>, extra = {}) => ({
  id, metric, t_start: t0, t_end: t1, value,
  evidence_tier: "E4", measurement_status: "M2", display: "experimental", caveat_key: "x", ...extra,
});

const facing = (share: number | null) => [
  ev("B3-0000", "B3", 0, 60, { kind: "summary", facing_share: share, no_face_share: share === null ? 1 : 0.1 }),
  ev("B3-0001", "B3", 0, 5, { kind: "window", facing_share: share, no_face_share: share === null ? 1 : 0.1 }),
  ev("B3-0002", "B3", 5, 10, { kind: "window", facing_share: share, no_face_share: share === null ? 1 : 0.1 }),
];

const s1 = ev("S1-0000", "S1", 0, 60, { kind: "window", wpm: 100, window_s: 30 }, { display: "measured" });

describe("report fixes (#322)", () => {
  it("shows Not measured with no data on the Facing row when unmeasured, and draws it when measured", () => {
    const off = render(<ReportView report={parsePayload({ ...base, events: [s1, ...facing(null)] })} />);
    const unmeasured = screen.getByTestId("lane-B3");
    expect(unmeasured).toHaveTextContent("Not measured");
    expect(unmeasured.querySelector("polyline")).toBeNull();
    expect(unmeasured.querySelectorAll("button")).toHaveLength(0);
    off.unmount();
    render(<ReportView report={parsePayload({ ...base, events: [s1, ...facing(0.8)] })} />);
    const measured = screen.getByTestId("lane-B3");
    expect(measured).not.toHaveTextContent("Not measured");
    expect(measured.querySelector("polyline")).not.toBeNull();
    expect(measured.querySelectorAll("button").length).toBeGreaterThan(0);
  });

  const slides = (metric: string) =>
    [0, 1, 2, 3].map((i) => ev(`${metric}-000${i}`, metric, 0, 0, { slide: i + 1, words: 10 }, { display: "measured" }));

  it("keeps per-slide D1a/D1c off the timeline and names their cards in plain words", () => {
    render(<ReportView report={parsePayload({ ...base, events: [s1, ...slides("D1a"), ...slides("D1c")] })} />);
    expect(screen.queryByTestId("lane-D1a")).toBeNull();
    expect(screen.queryByTestId("lane-D1c")).toBeNull();
    const clutter = screen.getByTestId("tile-D1a");
    expect(clutter).toHaveTextContent("Slide clutter");
    expect(clutter).toHaveTextContent("4");
    expect(clutter).not.toHaveTextContent(/timed events/);
    expect(screen.getByTestId("tile-D1c")).toHaveTextContent("Slide contrast");
    const tiles = screen.getByTestId("tile-D1a").closest("ul")!;
    expect(tiles.textContent ?? "").not.toMatch(/D1A|D1C/);
  });

  it("shows a Fillers row for timed fillers, and a true count when only the summary row exists", () => {
    const timedF = [
      ev("S3-0000", "S3", 12, 12.4, { kind: "filler", word: "um" }),
      ev("S3-0001", "S3", 0, 60, { kind: "summary", count: 1 }),
    ];
    const a = render(<ReportView report={parsePayload({ ...base, events: [s1, ...timedF] })} />);
    expect(screen.getByTestId("lane-S3")).toBeInTheDocument();
    expect(screen.getByTestId("tile-S3")).toHaveTextContent("1");
    a.unmount();
    const none = [ev("S3-0000", "S3", 0, 60, { kind: "summary", count: 0 })];
    render(<ReportView report={parsePayload({ ...base, events: [s1, ...none] })} />);
    expect(screen.queryByTestId("lane-S3")).toBeNull();
    expect(screen.getByTestId("tile-S3")).toHaveTextContent("0");
    expect(screen.getByTestId("tile-S3")).not.toHaveTextContent(/\b1\b/);
  });

  it("drops raw reason codes from What we did not assess", () => {
    const line =
      "Gesture and hand movement (B1) were not assessed: your hands were not reliably in the frame (upper_body_not_present).";
    render(<ReportView report={parsePayload({ ...base, events: [s1], what_we_did_not_assess: [line] })} />);
    const section = screen.getByRole("heading", { name: "What we did not assess" }).closest("section")!;
    const li = within(section).getByText(/hands were not reliably in the frame/);
    expect(li.textContent).not.toMatch(/_/);
    expect(li.textContent).toContain("(B1)");
    expect(li.textContent).toMatch(/in the frame\.$/);
  });

  it("marks the upload button as print-hidden and the print stylesheet hides it", () => {
    render(<ReportView report={parsePayload({ ...base, events: [s1] })} />);
    const again = screen.getByRole("link", { name: /upload another talk/i }).parentElement!;
    expect(again).toHaveAttribute("data-print-hide");
    const css = readFileSync(`${__dirname}/report.module.css`, "utf8");
    const print = css.slice(css.indexOf("@media print", css.indexOf("Save as PDF uses")));
    expect(print).toMatch(/\.again[\s\S]*?display:\s*none\s*!important/);
    expect(print).toMatch(/\[data-print-hide\]/);
  });
});
