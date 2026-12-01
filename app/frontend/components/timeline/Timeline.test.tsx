import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Timeline from "./Timeline";
import type { TimelineEvent } from "./labels";
import { parsePayload } from "../../app/report/payload";
import fixture from "../profile/fixtures/real1-report.json";

const legend = parsePayload(fixture).legend;

const ev = (id: string, metric: string, t_start: number, t_end: number, value = {}): TimelineEvent => ({
  id,
  metric,
  t_start,
  t_end,
  value,
});

const sample: TimelineEvent[] = [
  ev("S1-0", "S1", 0, 30, { wpm: 130 }),
  ev("S2-0", "S2", 62.19, 71.04, { pause_s: 8.85 }),
  ev("S3-0", "S3", 99.91, 99.91, { word: "um" }),
];

describe("Timeline", () => {
  it("seeks to the event start on click", () => {
    const onSeek = vi.fn();
    render(<Timeline events={sample} durationS={200} onSeek={onSeek} />);
    fireEvent.click(screen.getByRole("button", { name: /Pauses, 1:02 to 1:11/ }));
    expect(onSeek).toHaveBeenCalledWith(62.19);
  });

  it("is operable from the keyboard and has text alternatives", () => {
    const onSeek = vi.fn();
    render(<Timeline events={sample} durationS={200} onSeek={onSeek} />);
    const btn = screen.getByRole("button", { name: /filler word "um"/ });
    btn.focus();
    expect(btn).toHaveFocus();
    expect(btn.tagName).toBe("BUTTON"); // Enter and Space activate native buttons
    fireEvent.click(btn);
    expect(onSeek).toHaveBeenCalledWith(99.91);
    expect(screen.getAllByRole("button")).toHaveLength(3);
    for (const b of screen.getAllByRole("button")) expect(b).toHaveAccessibleName(/Seek to/);
  });

  it("seeks to the clicked position on the track background", () => {
    const onSeek = vi.fn();
    render(<Timeline events={sample} durationS={200} onSeek={onSeek} />);
    const track = screen.getByTestId("lane-S1").querySelector("div") as HTMLElement;
    track.getBoundingClientRect = () => ({ left: 100, width: 400 }) as DOMRect;
    fireEvent.click(track, { clientX: 300 });
    expect(onSeek).toHaveBeenCalledWith(100);
  });

  it("renders with zero events", () => {
    render(<Timeline events={[]} durationS={200} onSeek={vi.fn()} />);
    expect(screen.getByTestId("timeline-empty")).toBeInTheDocument();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("renders 500 events", () => {
    const many = Array.from({ length: 500 }, (_, i) => ev(`S3-${i}`, "S3", i * 0.4, i * 0.4, { word: "um" }));
    render(<Timeline events={many} durationS={200} onSeek={vi.fn()} />);
    expect(screen.getAllByRole("button")).toHaveLength(500);
  });

  it("handles a zero duration without crashing", () => {
    render(<Timeline events={sample} durationS={0} onSeek={vi.fn()} />);
    expect(screen.getAllByRole("button")).toHaveLength(3);
  });

  it("shows AI notes as numbered markers that seek to their time", () => {
    const onSeek = vi.fn();
    render(
      <Timeline
        events={sample}
        durationS={100}
        onSeek={onSeek}
        notes={[
          { t: 5, label: "introduction" },
          { t: 40, label: "word choice" },
        ]}
      />,
    );
    expect(screen.getByTestId("lane-notes")).toBeInTheDocument();
    const second = screen.getByRole("button", { name: /^Note 2, word choice, at 0:40/ });
    expect(second).toHaveTextContent("2");
    fireEvent.click(second);
    expect(onSeek).toHaveBeenCalledWith(40);
  });
  it("says Not measured and draws no line for a row whose events carry no value", () => {
    const evs = [
      ev("B3-0", "B3", 0, 30, { kind: "window", facing_share: null }),
      ev("B3-1", "B3", 30, 60, { kind: "window", facing_share: null }),
      ev("S1-0", "S1", 0, 30, { kind: "window", wpm: 130 }),
    ];
    const { container } = render(<Timeline events={evs} durationS={60} onSeek={vi.fn()} legend={legend} />);
    const lane = screen.getByTestId("lane-B3");
    expect(lane).toHaveTextContent("Not measured");
    expect(lane.querySelector("polyline")).toBeNull();
    expect(lane.querySelectorAll("button")).toHaveLength(0);
    expect(container.querySelector('[data-testid="lane-S1"]')).not.toHaveTextContent("Not measured");
  });

  it("shows plain row names with a unit and a unit on the time axis, from the legend copy", () => {
    render(<Timeline events={sample} durationS={100} onSeek={vi.fn()} legend={legend} />);
    expect(screen.getByTestId("lane-S1")).toHaveTextContent("words/min");
    expect(screen.getByTestId("lane-S2")).toHaveTextContent("seconds");
    expect(screen.getByTestId("time-axis-label")).toHaveTextContent("minutes:seconds");
  });

  it("never names an unknown row by its raw id when the legend is present", () => {
    render(<Timeline events={[ev("X9-0", "X9", 0, 5, {})]} durationS={10} onSeek={vi.fn()} legend={legend} />);
    expect(screen.getByTestId("lane-X9")).toHaveTextContent(legend!.unnamed_measure);
    expect(screen.getByTestId("lane-X9").textContent).not.toContain("X9");
  });

  it("keeps static per-slide D1a and D1c events off the timeline", () => {
    const evs = [
      ev("S1-0", "S1", 0, 30, { kind: "window", wpm: 130 }),
      ev("D1a-0", "D1a", 0, 0, { slide: 1, words: 40 }),
      ev("D1c-0", "D1c", 0, 0, { slide: 1, min_ratio: 4.5 }),
    ];
    render(<Timeline events={evs} durationS={60} onSeek={vi.fn()} legend={legend} />);
    expect(screen.queryByTestId("lane-D1a")).toBeNull();
    expect(screen.queryByTestId("lane-D1c")).toBeNull();
    expect(screen.getByTestId("lane-S1")).toBeInTheDocument();
  });

  it("shows empty timeline state when only summary rows are present", () => {
    render(<Timeline events={[ev("S3-0", "S3", 0, 60, { kind: "summary", count: 0 })]} durationS={60} onSeek={vi.fn()} />);
    expect(screen.getByTestId("timeline-empty")).toBeInTheDocument();
  });
});
