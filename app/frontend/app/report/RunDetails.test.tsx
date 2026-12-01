import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ReportView from "./ReportView";
import RunDetails from "./RunDetails";
import { parsePayload } from "./payload";
import type { RunDetailsCopy, RunMeta } from "./payload";

const COPY: RunDetailsCopy = {
  copy: {
    title: "Run details",
    intro: "How the software ran on this computer. This describes the run, not you, and is never used in your measurements or notes.",
    total: "Whole run",
    stage_col: "Step",
    time_col: "Time (s)",
    cpu_col: "CPU use (%, mean / peak)",
    ram_col: "App memory (MB, mean / peak)",
    gpu_col: "GPU use (%, mean / peak)",
    vram_col: "GPU memory in use (MB, mean / peak)",
    vram_note: "GPU memory is for the whole card, so other programs count too.",
    devices_title: "Where each model ran",
    ai_title: "AI steps",
    ai_cols: {
      step: "Step",
      provider: "Provider",
      model: "Model",
      attempts: "Attempts",
      seconds: "Seconds per attempt",
      outcome: "Outcome",
    },
    not_available: "not available",
    sampling_off: "Hardware sampling was turned off in Settings.",
    fallback_title: "Fell back to the CPU",
  },
  stages: {
    demux: "Reading the video",
    transcribe: "Writing down what you said",
    store: "Saving your profile",
  },
  ai_steps: {
    criteria_draft: "Suggest checklist",
    ai_notes: "AI notes",
  },
  outcomes: {
    ok: "Worked",
    busy: "Provider busy",
    no_credit: "No credit",
    bad_key: "Key not accepted",
    error: "Error",
  },
  slots: {
    asr: "Speech-to-text",
    pose: "Body and face tracking",
  },
};

const META: RunMeta = {
  pipeline_version: "0.2.0",
  config_hash: "sha256:abc",
  total_seconds: 12.5,
  stages: [
    {
      stage: "demux",
      seconds: 1.5,
      hardware: {
        samples: 2,
        cpu_percent: { mean: 22.5, peak: 40.0 },
        ram_mb: { mean: 180, peak: 210 },
        gpu_percent: null,
        vram_mb: null,
      },
    },
    {
      stage: "transcribe",
      seconds: 10.0,
      hardware: {
        samples: 10,
        cpu_percent: { mean: 35.0, peak: 50.0 },
        ram_mb: { mean: 640, peak: 720 },
        gpu_percent: { mean: 72.0, peak: 88.0 },
        vram_mb: { mean: 2100, peak: 2400 },
      },
    },
    { stage: "store", seconds: 1.0, hardware: null },
  ],
  ai_steps: [
    {
      step: "criteria_draft",
      provider: "gemini",
      model: "gemini-2.5-flash",
      attempts: 1,
      seconds_per_attempt: [0.9],
      outcome: "ok",
    },
    {
      step: "ai_notes",
      provider: "anthropic",
      model: "claude-sonnet",
      attempts: 2,
      seconds_per_attempt: [1.4, 2.1],
      outcome: "busy",
    },
  ],
  devices: {
    asr: {
      requested: "gpu",
      device: "cpu",
      device_class: "CPU, 8 threads",
      cpu_threads: 8,
      fallback: "out_of_memory",
    },
    pose: {
      requested: "auto",
      device: "cpu",
      device_class: "CPU, 8 threads",
      cpu_threads: 8,
      fallback: null,
    },
  },
  fallbacks: [
    { slot: "asr", text: "Speech-to-text: ran on the CPU instead of the GPU because the GPU ran out of memory." },
  ],
  hardware: {
    sampled: true,
    interval_s: 1.0,
    gpu_counters: true,
    samples: 12,
    cpu_percent: { mean: 31.0, peak: 50.0 },
    ram_mb: { mean: 560, peak: 720 },
    gpu_percent: { mean: 65.0, peak: 88.0 },
    vram_mb: { mean: 2000, peak: 2400 },
  },
};

describe("RunDetails", () => {
  it("renders nothing when run_meta or copy is absent", () => {
    const { container } = render(<RunDetails meta={null} copy={COPY} />);
    expect(container).toBeEmptyDOMElement();
    const { container: c2 } = render(<RunDetails meta={META} copy={null} />);
    expect(c2).toBeEmptyDOMElement();
  });

  it("renders a collapsible panel with timings, hardware counters, not available cells, devices, fallbacks, and AI steps", () => {
    render(<RunDetails meta={META} copy={COPY} />);
    const details = screen.getByTestId("run-details") as HTMLDetailsElement;
    expect(details.open).toBe(false);
    expect(details).toHaveTextContent("Run details");
    expect(details).toHaveTextContent("Whole run: 12.5 s");
    expect(details).toHaveTextContent("describes the run, not you");

    const fallbacks = screen.getByTestId("run-details-fallbacks");
    expect(fallbacks).toHaveTextContent("Fell back to the CPU");
    expect(fallbacks).toHaveTextContent("ran out of memory");

    const devices = screen.getByTestId("run-details-devices");
    expect(devices).toHaveTextContent("Speech-to-text: CPU, 8 threads");
    expect(devices).toHaveTextContent("Body and face tracking: CPU, 8 threads");

    const stages = screen.getByTestId("run-details-stages");
    expect(stages).toHaveTextContent("Writing down what you said");
    expect(stages).toHaveTextContent("72 / 88");
    expect(stages).toHaveTextContent("2100 / 2400");
    expect(within(stages).getAllByText("not available").length).toBeGreaterThan(0);
    expect(stages).toHaveTextContent("Whole run");
    expect(stages).toHaveTextContent("GPU memory is for the whole card");

    const ai = screen.getByTestId("run-details-ai");
    expect(ai).toHaveTextContent("Suggest checklist");
    expect(ai).toHaveTextContent("gemini-2.5-flash");
    expect(ai).toHaveTextContent("Worked");
    expect(ai).toHaveTextContent("AI notes");
    expect(ai).toHaveTextContent("1.4 s, 2.1 s");
    expect(ai).toHaveTextContent("Provider busy");
  });

  it("shows sampling-off copy and hides hardware columns when sampling was disabled", () => {
    const off: RunMeta = {
      ...META,
      fallbacks: [],
      hardware: { sampled: false },
    };
    render(<RunDetails meta={off} copy={COPY} />);
    expect(screen.getByTestId("run-details-sampling-off")).toHaveTextContent(
      "Hardware sampling was turned off in Settings.",
    );
    expect(screen.queryByText("CPU use (%, mean / peak)")).toBeNull();
    expect(screen.queryByTestId("run-details-fallbacks")).toBeNull();
  });

  it("renders inside ReportView and keeps run_meta in Download JSON export", async () => {
    const raw = {
      session_id: "s-run",
      pipeline_version: "0.2.0",
      config_hash: "sha256:abc",
      talk_type: "voice_only",
      context: "class",
      overall_score: null,
      events: [],
      observations: [],
      ai_tag: null,
      what_we_did_not_assess: [],
      run_meta: META,
      run_details_copy: COPY,
    };
    const parsed = parsePayload(raw);
    expect(parsed.run_meta?.total_seconds).toBe(12.5);

    const blobs: Blob[] = [];
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    const origClick = HTMLAnchorElement.prototype.click;
    URL.createObjectURL = vi.fn((b: Blob) => {
      blobs.push(b);
      return "blob:test";
    });
    URL.revokeObjectURL = vi.fn();
    HTMLAnchorElement.prototype.click = vi.fn();

    render(<ReportView report={parsed} />);
    expect(screen.getByTestId("run-details")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Download JSON" }));
    expect(blobs).toHaveLength(1);
    const exported = JSON.parse(await blobs[0].text()) as { run_meta?: RunMeta };
    expect(exported.run_meta?.total_seconds).toBe(12.5);
    expect(exported.run_meta?.devices?.asr?.device_class).toBe("CPU, 8 threads");

    URL.createObjectURL = origCreate;
    URL.revokeObjectURL = origRevoke;
    HTMLAnchorElement.prototype.click = origClick;
  });
});
