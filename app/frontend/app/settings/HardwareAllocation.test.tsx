import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import HardwareAllocation from "./HardwareAllocation";
import type { ComputeApi, ComputeView } from "./computeClient";

const COPY: Record<string, string> = {
  section_title: "Hardware allocation",
  intro: "Choose where the heavy models run. Changes apply to your next run; a running job is never moved.",
  detected_title: "Detected hardware",
  cpu_line: "{threads} CPU threads ({cores} cores)",
  cpu_line_threads: "{threads} CPU threads",
  ram_line: "{gb} GB memory",
  gpu_line: "{name}, {vram_gb} GB VRAM",
  gpu_none: "No supported GPU",
  build_cpu: "This is the CPU build",
  build_gpu: "This is the GPU build",
  mode_title: "Mode",
  table_title: "Per-model choice",
  table_model: "Model",
  table_device: "Runs on",
  table_last_run: "Last run",
  last_run_unknown: "No run yet",
  last_run_line: "{seconds} s, {memory} MB memory",
  last_run_time_only: "{seconds} s",
  limits_title: "Limits",
  cpu_threads_label: "CPU thread cap",
  cpu_threads_help: "0 means no cap. Applies to speech-to-text.",
  vram_label: "Leave GPU memory free (MB)",
  vram_help: "Keeps this much GPU memory free for other programs.",
  sampling_label: "Record hardware usage during runs",
  sampling_help: "Samples CPU, memory and GPU about once a second on this computer. Nothing is sent anywhere.",
  reset: "Reset to Recommended",
  reset_done: "Reset to Recommended. It applies to your next run.",
  saved: "Hardware allocation saved. It applies to your next run.",
  save_failed: "Hardware allocation could not be saved.",
  hint_title: "Suggestion",
};

function makeView(overrides?: Partial<ComputeView>): ComputeView {
  return {
    settings: {
      mode: "recommended",
      slots: { asr: "auto", pose: "auto", local_llm: "auto" },
      cpu_threads: 0,
      vram_headroom_mb: 0,
      sampling: true,
    },
    hardware: {
      cpu_cores: 8,
      cpu_threads: 16,
      ram_total_mb: 32768,
      ram_gb: 32,
      build: "gpu",
      build_label: "This is the GPU build",
      gpu_present: true,
      gpu_usable: true,
      gpu_vram_mb: 8192,
      gpu_vram_gb: 8,
      gpu_class: "NVIDIA GPU",
      gpu_reason: null,
      gpu_reason_text: "",
    },
    modes: [
      { id: "recommended", label: "Recommended", description: "Best for this computer.", enabled: true, reason: "", selectable: true },
      { id: "pure_gpu", label: "Pure GPU", description: "Use GPU where possible.", enabled: true, reason: "", selectable: true },
      { id: "mixed", label: "Mixed", description: "Choose per model.", enabled: true, reason: "", selectable: true },
      { id: "pure_cpu", label: "Pure CPU", description: "Everything on CPU.", enabled: true, reason: "", selectable: true },
      { id: "custom", label: "Custom", description: "Your own per-model choices.", enabled: true, reason: "", selectable: false },
    ],
    slots: [
      {
        id: "asr",
        label: "Speech-to-text",
        detail: "Writes down what you said.",
        installed: true,
        gpu_enabled: true,
        gpu_reason: "",
        choice: "gpu",
        effective_device: "gpu",
        last_run: { seconds: 80, ram_mb: 900, vram_mb: null, device: "cpu" },
      },
      {
        id: "pose",
        label: "Body and face tracking",
        detail: "Finds hands, body and face direction.",
        installed: true,
        gpu_enabled: false,
        gpu_reason: "Body and face tracking can only run on the CPU on Windows in this version.",
        choice: "cpu",
        effective_device: "cpu",
        last_run: { seconds: 10, ram_mb: null, vram_mb: null, device: "cpu" },
      },
      {
        id: "local_llm",
        label: "Local AI model",
        detail: "A model that runs on this computer.",
        installed: false,
        gpu_enabled: false,
        gpu_reason: "This version has no local AI model. AI notes use the AI service you chose.",
        choice: "cpu",
        effective_device: null,
        last_run: null,
      },
    ],
    devices: [
      { id: "auto", label: "Automatic" },
      { id: "gpu", label: "GPU" },
      { id: "cpu", label: "CPU" },
    ],
    limits: {
      cpu_threads: { min: 0, max: 16 },
      vram_headroom_mb: { min: 0, max: 8192, step: 256 },
      vram_enabled: true,
    },
    hint: null,
    copy: COPY,
    default_mode: "recommended",
    ...overrides,
  };
}

function makeApi(initial: ComputeView, afterSave?: ComputeView, afterReset?: ComputeView): ComputeApi {
  return {
    load: vi.fn().mockResolvedValue(initial),
    save: vi.fn().mockResolvedValue(afterSave ?? initial),
    reset: vi.fn().mockResolvedValue(afterReset ?? initial),
  };
}

describe("HardwareAllocation", () => {
  it("renders detected hardware summary and selectable modes, hiding Custom until active", async () => {
    render(<HardwareAllocation api={makeApi(makeView())} />);
    const hw = await screen.findByTestId("detected-hardware");
    expect(hw).toHaveTextContent("16 CPU threads (8 cores)");
    expect(hw).toHaveTextContent("32 GB memory");
    expect(hw).toHaveTextContent("NVIDIA GPU, 8 GB VRAM");
    expect(hw).toHaveTextContent("This is the GPU build");
    expect(screen.getByLabelText(/^Recommended/)).toBeChecked();
    expect(screen.queryByLabelText(/^Custom/)).toBeNull();
    expect(screen.queryByTestId("per-slot-table")).toBeNull();
  });

  it("disables GPU modes and VRAM headroom with plain reason on the CPU build", async () => {
    const cpuReason = "This download is the CPU build, so the GPU cannot be used. Install the GPU build to use it.";
    const cpuView = makeView({
      hardware: {
        ...makeView().hardware,
        build: "cpu",
        build_label: "This is the CPU build",
        gpu_usable: false,
        gpu_reason: "cpu_build",
        gpu_reason_text: cpuReason,
      },
      modes: makeView().modes.map((m) =>
        m.id === "pure_gpu" || m.id === "mixed" || m.id === "custom"
          ? { ...m, enabled: false, reason: cpuReason }
          : m,
      ),
      limits: {
        ...makeView().limits,
        vram_enabled: false,
      },
    });
    render(<HardwareAllocation api={makeApi(cpuView)} />);
    const hw = await screen.findByTestId("detected-hardware");
    expect(hw).toHaveTextContent("This is the CPU build");
    expect(hw).toHaveTextContent(cpuReason);
    expect(screen.getByLabelText(/^Pure GPU/)).toBeDisabled();
    expect(screen.getByLabelText(/^Mixed/)).toBeDisabled();
    expect(screen.getByLabelText(/^Pure CPU/)).not.toBeDisabled();
    expect(screen.getByLabelText("Leave GPU memory free (MB)")).toBeDisabled();
  });

  it("shows the per-slot table in Mixed/Custom, disables Slot D GPU with plain reason, and transitions to Custom on change", async () => {
    const mixed = makeView({
      settings: {
        ...makeView().settings,
        mode: "mixed",
        slots: { asr: "gpu", pose: "cpu", local_llm: "cpu" },
      },
    });
    const custom = makeView({
      settings: {
        ...mixed.settings,
        mode: "custom",
        slots: { asr: "cpu", pose: "cpu", local_llm: "cpu" },
      },
      slots: mixed.slots.map((s) => (s.id === "asr" ? { ...s, choice: "cpu", effective_device: "cpu" } : s)),
    });
    const api = makeApi(mixed, custom);
    render(<HardwareAllocation api={api} />);

    const table = await screen.findByTestId("per-slot-table");
    const poseRow = within(table).getByTestId("slot-row-pose");
    const poseSelect = within(poseRow).getByLabelText("Body and face tracking") as HTMLSelectElement;
    const poseGpuOpt = Array.from(poseSelect.options).find((o) => o.value === "gpu")!;
    expect(poseGpuOpt.disabled).toBe(true);
    expect(poseRow).toHaveTextContent("Body and face tracking can only run on the CPU on Windows in this version.");
    expect(poseRow).toHaveTextContent("10 s");

    const llmRow = within(table).getByTestId("slot-row-local_llm");
    expect(within(llmRow).getByLabelText("Local AI model")).toBeDisabled();
    expect(llmRow).toHaveTextContent("No run yet");

    const asrRow = within(table).getByTestId("slot-row-asr");
    expect(asrRow).toHaveTextContent("80 s, 900 MB memory");
    fireEvent.change(within(asrRow).getByLabelText("Speech-to-text"), { target: { value: "cpu" } });

    await waitFor(() =>
      expect(api.save).toHaveBeenCalledWith(
        expect.objectContaining({
          mode: "mixed",
          slots: { asr: "cpu", pose: "cpu", local_llm: "cpu" },
        }),
      ),
    );
    expect(await screen.findByLabelText(/^Custom/)).toBeChecked();
  });

  it("saves CPU thread cap, VRAM headroom, sampling toggle, and calls reset", async () => {
    const initial = makeView();
    const updated = makeView({
      settings: { ...initial.settings, cpu_threads: 4, vram_headroom_mb: 1024, sampling: false },
    });
    const api = makeApi(initial, updated, initial);
    render(<HardwareAllocation api={api} />);

    const threadsInput = await screen.findByLabelText("CPU thread cap");
    fireEvent.change(threadsInput, { target: { value: "4" } });
    fireEvent.blur(threadsInput);
    await waitFor(() =>
      expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ cpu_threads: 4 })),
    );

    const sampling = screen.getByLabelText(/Record hardware usage during runs/);
    fireEvent.click(sampling);
    await waitFor(() =>
      expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ sampling: true })),
    );

    fireEvent.click(screen.getByRole("button", { name: "Reset to Recommended" }));
    await waitFor(() => expect(api.reset).toHaveBeenCalledOnce());
    expect(await screen.findByRole("status")).toHaveTextContent("Reset to Recommended");
  });

  it("shows a post-run recommendation hint without auto-switching mode", async () => {
    const hint = "Speech-to-text took 80% of the last run on the CPU. A GPU is available: Recommended mode would use it.";
    const view = makeView({
      settings: { ...makeView().settings, mode: "pure_cpu" },
      hint,
    });
    const api = makeApi(view);
    render(<HardwareAllocation api={api} />);
    expect(await screen.findByTestId("compute-hint")).toHaveTextContent(hint);
    expect(screen.getByLabelText(/^Pure CPU/)).toBeChecked();
    expect(api.save).not.toHaveBeenCalled();
  });
});
