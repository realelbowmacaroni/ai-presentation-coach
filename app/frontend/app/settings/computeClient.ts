import { ApiError } from "../../lib/api";

export type ComputeDevice = "auto" | "gpu" | "cpu";

export interface ComputeSettingsState {
  mode: string;
  slots: Record<string, ComputeDevice>;
  cpu_threads: number;
  vram_headroom_mb: number;
  sampling: boolean;
}

export interface ComputeHardware {
  cpu_cores: number | null;
  cpu_threads: number;
  ram_total_mb: number | null;
  ram_gb: number | null;
  build: "gpu" | "cpu";
  build_label: string;
  gpu_present: boolean;
  gpu_usable: boolean;
  gpu_vram_mb: number | null;
  gpu_vram_gb: number | null;
  gpu_class: string | null;
  gpu_reason: string | null;
  gpu_reason_text: string;
}

export interface ComputeModeOption {
  id: string;
  label: string;
  description: string;
  enabled: boolean;
  reason: string;
  selectable: boolean;
}

export interface SlotLastRun {
  seconds: number;
  ram_mb: number | null;
  vram_mb: number | null;
  device: string | null;
}

export interface ComputeSlotOption {
  id: string;
  label: string;
  detail: string;
  installed: boolean;
  gpu_enabled: boolean;
  gpu_reason: string;
  choice: ComputeDevice;
  effective_device: string | null;
  last_run: SlotLastRun | null;
}

export interface ComputeDeviceLabel {
  id: ComputeDevice;
  label: string;
}

export interface ComputeLimits {
  cpu_threads: { min: number; max: number };
  vram_headroom_mb: { min?: number; max?: number; step?: number };
  vram_enabled: boolean;
}

export interface ComputeView {
  settings: ComputeSettingsState;
  hardware: ComputeHardware;
  modes: ComputeModeOption[];
  slots: ComputeSlotOption[];
  devices: ComputeDeviceLabel[];
  limits: ComputeLimits;
  hint: string | null;
  copy: Record<string, string>;
  default_mode: string;
}

export interface ComputeUpdate {
  mode: string;
  slots?: Record<string, ComputeDevice>;
  cpu_threads: number;
  vram_headroom_mb: number;
  sampling: boolean;
}

export interface ComputeApi {
  load: () => Promise<ComputeView>;
  save: (update: ComputeUpdate) => Promise<ComputeView>;
  reset: () => Promise<ComputeView>;
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

async function call(path: string, init?: RequestInit): Promise<ComputeView> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) throw new ApiError(`Request failed: ${path}`, res.status);
  return (await res.json()) as ComputeView;
}

export const httpComputeApi: ComputeApi = {
  load: () => call("/api/compute"),
  save: (update) =>
    call("/api/compute", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }),
  reset: () => call("/api/compute/reset", { method: "POST" }),
};
