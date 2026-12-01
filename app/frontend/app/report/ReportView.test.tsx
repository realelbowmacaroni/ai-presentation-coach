import { readFileSync } from "node:fs";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { fmtTime } from "../../components/timeline";
import ReportView from "./ReportView";
import { parsePayload } from "./payload";
import sample from "../../components/profile/fixtures/real1-report.json";

const raw = {
  session_id: "s1",
  pipeline_version: "0.1.0",
  config_hash: "sha256:abc",
  talk_type: "voice_only",
  context: "class",
  overall_score: null,
  shadow_ratings: [{ dimension: "organization", rating_0_4: 3 }],
  events: [
    {
      id: "S1-0000", metric: "S1", t_start: 0, t_end: 30,
      value: { kind: "window", wpm: 106, window_s: 30 },
      evidence_tier: "E4", measurement_status: "M2", display: "measured", caveat_key: "wpm_no_target",
    },
    {
      id: "S3-0000", metric: "S3", t_start: 40, t_end: 40.4,
      value: { word: "um" },
      evidence_tier: "E4", measurement_status: "M3", display: "experimental", caveat_key: "filler_experimental",
    },
  ],
  observations: [
    { area: "organization", text: "The talk announces three points and follows them in order.", t_start: 60, t_end: 90, quote: "three things" },
  ],
  ai_tag: "AI-written, unvalidated",
  what_we_did_not_assess: ["Gesture and hand movement (B1) were not assessed: your hands were not reliably in the frame."],
  legend: sample.legend,
};

describe("ReportView", () => {
  it("renders observations with the AI tag and the not-assessed list", () => {
    render(<ReportView report={parsePayload(raw)} />);
    expect(screen.getByText(/AI-written, unvalidated/)).toBeInTheDocument();
    expect(screen.getByText(/three points/)).toBeInTheDocument();
    expect(screen.getByText(/hands were not reliably in the frame/)).toBeInTheDocument();
    expect(screen.getByText(/no overall score/i)).toBeInTheDocument();
    const legend = screen.getByTestId("legend");
    expect(legend).toHaveTextContent("How to read this profile");
    for (const k of ["E1", "E2", "E3", "E4", "M2", "Experimental"]) expect(legend).toHaveTextContent(k);
    for (const t of [
      "Tested in controlled studies (E1)",
      "Linked in studies, cause not proven (E2)",
      "Based on a learning principle (E3)",
      "Research is mixed or only describes it (E4)",
      "Not yet checked against human raters (M2)",
      "Measured: a direct count or timing",
      "Experimental: an early measurement",
    ])
      expect(legend).toHaveTextContent(t);
    expect(legend.textContent ?? "").not.toMatch(/\b(good|bad|poor)\b/i);
    expect(legend.textContent ?? "").not.toMatch(/correlational/i);
  });

  it("has a timeline legend with lanes, units and marks, and the sample shows no raw keys or codes", () => {
    render(<ReportView report={parsePayload(sample)} />);
    const tl = screen.getByTestId("timeline-legend");
    for (const t of ["Pace", "words per minute", "Pauses", "Shaded span", "minutes:seconds", "Not measured"])
      expect(tl).toHaveTextContent(t);
    expect(tl.textContent ?? "").not.toMatch(/(good|bad|poor)|aim for/i);
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/no pdf track a|wrists_not_in_frame|upper_body_not_present/i);
    expect(screen.getAllByText(/Slide metrics|do not apply/).length).toBeGreaterThan(0);
  });

  it("labels a no-deck talk as No slides, not Voice-only", () => {
    render(<ReportView report={parsePayload(raw)} />);
    expect(screen.getByText("No slides")).toBeInTheDocument();
    expect(screen.queryByText("Voice-only")).toBeNull();
  });

  it("never renders shadow ratings or M3 events", () => {
    const { container } = render(<ReportView report={parsePayload(raw)} />);
    const html = container.innerHTML.toLowerCase();
    expect(html).not.toContain("shadow");
    expect(html).not.toContain("rating_0_4");
    expect(html).not.toContain("s3-0000");
  });

  it("rejects a payload with a non-null overall score", () => {
    expect(() => parsePayload({ ...raw, overall_score: 3.5 })).toThrow();
  });
});

describe("ReportView skip reasons", () => {
  it("shows the no-key and provider-error lines in What we did not assess", () => {
    const payload = {
      ...raw,
      what_we_did_not_assess: [
        "llm_no_key",
        "AI-written observations are not available for this run: the AI service could not be reached or declined the request.",
      ],
    };
    render(<ReportView report={parsePayload(payload)} />);
    const section = screen.getByRole("heading", { name: "What we did not assess" }).closest("section")!;
    expect(section).not.toHaveTextContent(/llm no key/i);
    expect(section).toHaveTextContent("Something was not assessed in this run.");
    expect(section).toHaveTextContent(/AI-written observations are not available for this run/);
  });
});

describe("ReportView actions", () => {
  it("offers Save as PDF (print) and Download JSON", () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    render(<ReportView report={parsePayload(raw)} />);
    screen.getByRole("button", { name: "Save as PDF" }).click();
    expect(print).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "Download JSON" })).toBeInTheDocument();
    print.mockRestore();
  });
});

describe("ReportView header and tiles", () => {
  it("shows the chips row: not a grade, setting, slides, talk length", () => {
    render(<ReportView report={parsePayload(raw)} />);
    const chips = within(screen.getByTestId("report-chips"));
    expect(chips.getByText("Not a grade · no overall score")).toBeInTheDocument();
    expect(chips.getByText("Class")).toBeInTheDocument();
    expect(chips.getByText("No slides")).toBeInTheDocument();
    // Talk length is the latest event end (the S1 window ends at 0:30).
    expect(chips.getByText("0:30")).toBeInTheDocument();
  });

  it("labels a deck talk as Slides", () => {
    render(<ReportView report={parsePayload({ ...raw, talk_type: "deck" })} />);
    expect(within(screen.getByTestId("report-chips")).getByText("Slides")).toBeInTheDocument();
  });

  it("renders one tile per shown metric and shows its card in the spotlight on click", () => {
    const scroll = vi.fn();
    const original = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = scroll;
    render(<ReportView report={parsePayload(raw)} />);
    expect(screen.getByRole("heading", { name: "Measurements" })).toBeInTheDocument();
    const tile = screen.getByTestId("tile-S1");
    expect(within(tile).getByText("106")).toBeInTheDocument();
    expect(within(tile).getByText("words per minute")).toBeInTheDocument();
    expect(within(tile).getByText("E4")).toBeInTheDocument();
    expect(within(tile).getByText("M2")).toBeInTheDocument();
    expect(screen.queryByTestId("tile-S3")).toBeNull();
    fireEvent.click(tile);
    expect(scroll).toHaveBeenCalled();
    const spot = document.getElementById("metric-spotlight")!;
    expect(scroll.mock.contexts[0]).toBe(spot);
    expect(spot).toHaveAttribute("data-metric", "S1");
    expect(tile).toHaveAttribute("aria-pressed", "true");
    Element.prototype.scrollIntoView = original;
  });

  it("explains the badges in a collapsible how-to", () => {
    render(<ReportView report={parsePayload(raw)} />);
    const how = screen.getByText("How to read this profile").closest("details")!;
    expect(how).not.toHaveAttribute("open");
    for (const k of ["E1", "E2", "E3", "E4", "M1", "M2"]) {
      expect(within(how).getByText(new RegExp(`\\(${k}\\):`))).toBeInTheDocument();
    }
    expect(within(how).getByText(/\(M3\):/)).toBeInTheDocument();
  });

  it("ends with an upload-another-talk link and a plain Slides heading", () => {
    render(<ReportView report={parsePayload({ ...raw, talk_type: "deck" })} />);
    expect(screen.getByRole("link", { name: /upload another talk/i })).toHaveAttribute("href", expect.stringMatching(/^\/consent/));
    expect(screen.getByRole("heading", { level: 2, name: "Slides" })).toBeInTheDocument();
    expect(screen.queryByText(/Track A/)).toBeNull();
  });

  describe("checklist", () => {
    const labels = { heading: "Your checklist", observed: "Observed", not_observed: "Not clearly observed" };
    const checklist = [
      { criterion: "States the main point early.", met: true, claim_timestamps: [4, 75] },
      { criterion: "Ends with a clear next step.", met: false, claim_timestamps: [] },
    ];
    const withChecklist = { ...raw, checklist, checklist_labels: labels };

    it("renders one row per item with config labels, timestamps and the AI tag", () => {
      render(<ReportView report={parsePayload(withChecklist)} />);
      const section = screen.getByRole("heading", { name: "Your checklist" }).closest("section")!;
      expect(within(section).getByText(/AI-written, unvalidated/)).toBeInTheDocument();
      const rows = within(section).getAllByTestId("checklist-item");
      expect(rows).toHaveLength(2);
      expect(rows[0]).toHaveTextContent("States the main point early.");
      expect(rows[0]).toHaveTextContent("Observed");
      expect(rows[0]).not.toHaveTextContent("Not clearly observed");
      expect(within(rows[0]).getAllByRole("button")).toHaveLength(2);
      expect(rows[1]).toHaveTextContent("Not clearly observed");
      expect(within(rows[1]).queryAllByRole("button")).toHaveLength(0);
      expect(section.textContent ?? "").not.toMatch(/\d+\s*(of|\/)\s*\d+|%|\b(good|bad|poor)\b/i);
    });

    it("seeks when a claim timestamp is clicked", () => {
      const original = Element.prototype.scrollIntoView;
      Element.prototype.scrollIntoView = vi.fn();
      render(<ReportView report={parsePayload(withChecklist)} />);
      const row = screen.getAllByTestId("checklist-item")[0];
      fireEvent.click(within(row).getByRole("button", { name: fmtTime(75) }));
      expect(screen.getByText(fmtTime(75), { selector: "strong" })).toBeInTheDocument();
      Element.prototype.scrollIntoView = original;
    });

    it("renders nothing for an empty checklist", () => {
      render(<ReportView report={parsePayload({ ...raw, checklist: [], checklist_labels: labels })} />);
      expect(screen.queryByRole("heading", { name: "Your checklist" })).toBeNull();
      expect(screen.queryAllByTestId("checklist-item")).toHaveLength(0);
    });

    it("renders no checklist when the ai_tag is wrong", () => {
      render(<ReportView report={parsePayload({ ...withChecklist, ai_tag: "AI-assisted, unvalidated" })} />);
      expect(screen.queryAllByTestId("checklist-item")).toHaveLength(0);
    });

    it("renders no checklist without labels", () => {
      render(<ReportView report={parsePayload({ ...withChecklist, checklist_labels: undefined })} />);
      expect(screen.queryAllByTestId("checklist-item")).toHaveLength(0);
    });
  });

  describe("UI-LEG and #322 report checks", () => {
    it("keeps D1a/D1c off the timeline and shows plain names with units on tiles and Slides cards", () => {
      const deckPayload = {
        ...raw,
        talk_type: "deck",
        events: [
          raw.events[0],
          {
            id: "D1a-0000", metric: "D1a", t_start: 0, t_end: 0,
            value: { slide: 1, words: 42, elements_total: 6, text_area_share: 0.35 },
            evidence_tier: "E3", measurement_status: "M2", display: "measured", caveat_key: "slide_density",
          },
          {
            id: "D1c-0000", metric: "D1c", t_start: 0, t_end: 0,
            value: { slide: 1, spans_measured: 4, min_ratio: 4.2, min_font_pt: 12, share_chars_below: 0.1 },
            evidence_tier: "E3", measurement_status: "M2", display: "measured", caveat_key: "slide_density",
          },
        ],
      };
      render(<ReportView report={parsePayload(deckPayload)} />);
      expect(screen.queryByTestId("lane-D1a")).toBeNull();
      expect(screen.queryByTestId("lane-D1c")).toBeNull();
      expect(screen.getByTestId("tile-D1a")).toHaveTextContent("Slide clutter");
      expect(screen.getByTestId("tile-D1a")).toHaveTextContent("elements per slide");
      expect(screen.getByTestId("tile-D1c")).toHaveTextContent("Slide contrast");
      expect(screen.getByTestId("tile-D1c")).toHaveTextContent("4.2:1");
      const slides = document.getElementById("slides")!;
      expect(slides).toHaveTextContent("Slide clutter");
      expect(slides).toHaveTextContent("Slide contrast");
    });

    it("shows 0 filler words without a Fillers lane for summary-only S3, and draws a lane for timed fillers", () => {
      const zero = {
        ...raw,
        events: [
          raw.events[0],
          {
            id: "S3-0000", metric: "S3", t_start: 0, t_end: 30,
            value: { kind: "summary", count: 0, by_word: {} },
            evidence_tier: "E4", measurement_status: "M2", display: "experimental", caveat_key: "filler_experimental",
          },
        ],
      };
      const first = render(<ReportView report={parsePayload(zero)} />);
      expect(screen.queryByTestId("lane-S3")).toBeNull();
      expect(screen.getByTestId("tile-S3")).toHaveTextContent("0");
      expect(screen.getByTestId("tile-S3")).not.toHaveTextContent(/\b1\b/);
      first.unmount();

      const one = {
        ...raw,
        events: [
          raw.events[0],
          {
            id: "S3-0000", metric: "S3", t_start: 10, t_end: 10.3,
            value: { kind: "filler", word: "um" },
            evidence_tier: "E4", measurement_status: "M2", display: "experimental", caveat_key: "filler_experimental",
          },
          {
            id: "S3-0001", metric: "S3", t_start: 0, t_end: 30,
            value: { kind: "summary", count: 1, by_word: { um: 1 } },
            evidence_tier: "E4", measurement_status: "M2", display: "experimental", caveat_key: "filler_experimental",
          },
        ],
      };
      render(<ReportView report={parsePayload(one)} />);
      expect(screen.getByTestId("lane-S3")).toBeInTheDocument();
      expect(screen.getByTestId("tile-S3")).toHaveTextContent("1");
    });

    it("hides print-only controls including Upload another talk in @media print", () => {
      const css = readFileSync(`${__dirname}/report.module.css`, "utf8");
      const print = css.slice(css.indexOf("@media print"));
      expect(print).toMatch(/\.again/);
      expect(print).toMatch(/\[data-print-hide\]/);
    });
  });
});
