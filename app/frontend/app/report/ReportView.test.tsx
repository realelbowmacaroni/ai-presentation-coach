import { render, screen } from "@testing-library/react";
import ReportView from "./ReportView";
import { parsePayload } from "./payload";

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
    expect(section).toHaveTextContent("Llm no key");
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
