"use client";

import { useEffect, useState } from "react";
import type { KeyboardEvent } from "react";
import { httpComputeApi } from "./computeClient";
import type { ComputeApi, ComputeDevice, ComputeSlotOption, ComputeUpdate, ComputeView } from "./computeClient";
import styles from "./hardware.module.css";

export interface HardwareAllocationProps {
  api?: ComputeApi;
}

function fmt(template: string | undefined, vars: Record<string, string | number>): string {
  if (!template) return "";
  return template.replace(/\{(\w+)\}/g, (_, k: string) => (k in vars ? String(vars[k]) : `{${k}}`));
}

function formatLastRun(slot: ComputeSlotOption, copy: Record<string, string>): string {
  const last = slot.last_run;
  if (!last) return copy.last_run_unknown ?? "";
  const mem =
    last.device === "gpu" ? (last.vram_mb ?? last.ram_mb) : (last.ram_mb ?? last.vram_mb);
  if (mem !== null && mem !== undefined) {
    return fmt(copy.last_run_line, { seconds: last.seconds, memory: Math.round(mem) });
  }
  return fmt(copy.last_run_time_only, { seconds: last.seconds });
}

export default function HardwareAllocation({ api = httpComputeApi }: HardwareAllocationProps) {
  const [view, setView] = useState<ComputeView | null>(null);
  const [threadsDraft, setThreadsDraft] = useState("0");
  const [vramDraft, setVramDraft] = useState("0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  function syncDrafts(v: ComputeView) {
    setThreadsDraft(String(v.settings.cpu_threads));
    setVramDraft(String(v.settings.vram_headroom_mb));
  }

  useEffect(() => {
    let live = true;
    api
      .load()
      .then((v) => {
        if (!live) return;
        setView(v);
        syncDrafts(v);
      })
      .catch(() => live && setError("Hardware allocation could not be loaded."));
    return () => {
      live = false;
    };
  }, [api]);

  if (!view) {
    return error ? (
      <p role="alert" className={styles.alert}>
        {error}
      </p>
    ) : (
      <p className="muted">Loading hardware allocation...</p>
    );
  }

  const { copy, hardware, limits, settings } = view;
  const showTable = settings.mode === "mixed" || settings.mode === "custom";
  const visibleModes = view.modes.filter((m) => m.selectable || m.id === settings.mode);

  async function push(update: ComputeUpdate, doneText?: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.save(update);
      setView(next);
      syncDrafts(next);
      setNotice(doneText ?? copy.saved ?? "");
    } catch {
      setError(copy.save_failed ?? "");
    } finally {
      setBusy(false);
    }
  }

  async function onReset() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.reset();
      setView(next);
      syncDrafts(next);
      setNotice(copy.reset_done ?? copy.saved ?? "");
    } catch {
      setError(copy.save_failed ?? "");
    } finally {
      setBusy(false);
    }
  }

  function currentNumbers() {
    const parsedThreads = Number.parseInt(threadsDraft, 10);
    const parsedVram = Number.parseInt(vramDraft, 10);
    return {
      cpu_threads: Number.isFinite(parsedThreads) ? parsedThreads : settings.cpu_threads,
      vram_headroom_mb: Number.isFinite(parsedVram) ? parsedVram : settings.vram_headroom_mb,
    };
  }

  function commitLimits() {
    const nums = currentNumbers();
    if (
      nums.cpu_threads === settings.cpu_threads &&
      nums.vram_headroom_mb === settings.vram_headroom_mb
    ) {
      syncDrafts(view!);
      return;
    }
    void push({
      mode: settings.mode,
      slots: settings.slots,
      cpu_threads: nums.cpu_threads,
      vram_headroom_mb: nums.vram_headroom_mb,
      sampling: settings.sampling,
    });
  }

  function onLimitKeyDown(ev: KeyboardEvent<HTMLInputElement>) {
    if (ev.key === "Enter") {
      ev.preventDefault();
      commitLimits();
    }
  }

  const cpuText =
    hardware.cpu_cores !== null
      ? fmt(copy.cpu_line, { threads: hardware.cpu_threads, cores: hardware.cpu_cores })
      : fmt(copy.cpu_line_threads, { threads: hardware.cpu_threads });

  const gpuText =
    hardware.gpu_present && hardware.gpu_class && hardware.gpu_vram_gb !== null
      ? fmt(copy.gpu_line, { name: hardware.gpu_class, vram_gb: hardware.gpu_vram_gb })
      : (copy.gpu_none ?? "");

  return (
    <section
      className={`card ${styles.section}`}
      aria-labelledby="hardware-alloc-h"
      data-testid="hardware-allocation"
    >
      <h2 id="hardware-alloc-h">{copy.section_title}</h2>
      {copy.intro && <p className={`muted ${styles.intro}`}>{copy.intro}</p>}

      {error && (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      <div className={styles.hwBox} data-testid="detected-hardware">
        <h3>{copy.detected_title}</h3>
        <ul className={styles.hwList}>
          {cpuText && <li>{cpuText}</li>}
          {hardware.ram_gb !== null && <li>{fmt(copy.ram_line, { gb: hardware.ram_gb })}</li>}
          {gpuText && <li>{gpuText}</li>}
          {hardware.build_label && <li>{hardware.build_label}</li>}
        </ul>
        {hardware.gpu_reason_text && <p className={styles.hwReason}>{hardware.gpu_reason_text}</p>}
      </div>

      {view.hint && (
        <p className={styles.hint} data-testid="compute-hint">
          {copy.hint_title && <strong>{copy.hint_title}: </strong>}
          {view.hint}
        </p>
      )}

      <fieldset className={styles.fieldset}>
        <legend>{copy.mode_title}</legend>
        {visibleModes.map((m) => {
          const checked = settings.mode === m.id;
          const disabled = busy || !m.enabled || (!m.selectable && !checked);
          return (
            <label
              key={m.id}
              className={styles.modeCard}
              data-selected={checked}
              data-disabled={!m.enabled}
            >
              <input
                type="radio"
                name="compute_mode"
                value={m.id}
                checked={checked}
                disabled={disabled}
                onChange={() => {
                  if (!m.selectable || !m.enabled) return;
                  const nums = currentNumbers();
                  void push({
                    mode: m.id,
                    cpu_threads: nums.cpu_threads,
                    vram_headroom_mb: nums.vram_headroom_mb,
                    sampling: settings.sampling,
                  });
                }}
              />
              <span className={styles.modeText}>
                <strong>{m.label}</strong>
                {m.description && <span className={styles.modeDesc}>{m.description}</span>}
                {!m.enabled && m.reason && <span className={styles.reason}>{m.reason}</span>}
              </span>
            </label>
          );
        })}
      </fieldset>

      {showTable && (
        <div data-testid="per-slot-table">
          <h3>{copy.table_title}</h3>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">{copy.table_model}</th>
                  <th scope="col">{copy.table_device}</th>
                  <th scope="col">{copy.table_last_run}</th>
                </tr>
              </thead>
              <tbody>
                {view.slots.map((slot) => (
                  <tr key={slot.id} data-testid={`slot-row-${slot.id}`}>
                    <td>
                      <span className={styles.slotName}>{slot.label}</span>
                      {slot.detail && <span className={styles.slotDetail}>{slot.detail}</span>}
                    </td>
                    <td>
                      <select
                        className={styles.slotSelect}
                        aria-label={slot.label}
                        value={slot.choice}
                        disabled={busy || !slot.installed}
                        onChange={(e) => {
                          const nextDevice = e.target.value as ComputeDevice;
                          const nums = currentNumbers();
                          void push({
                            mode: settings.mode === "mixed" ? "mixed" : "custom",
                            slots: { ...settings.slots, [slot.id]: nextDevice },
                            cpu_threads: nums.cpu_threads,
                            vram_headroom_mb: nums.vram_headroom_mb,
                            sampling: settings.sampling,
                          });
                        }}
                      >
                        {view.devices.map((d) => (
                          <option
                            key={d.id}
                            value={d.id}
                            disabled={d.id === "gpu" && !slot.gpu_enabled}
                          >
                            {d.label}
                          </option>
                        ))}
                      </select>
                      {slot.gpu_reason && <p className={styles.reason}>{slot.gpu_reason}</p>}
                    </td>
                    <td>{formatLastRun(slot, copy)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div>
        <h3>{copy.limits_title}</h3>
        <div className={styles.limitsGrid}>
          <div className={styles.field}>
            <label htmlFor="compute-cpu-threads" className={styles.fieldLabel}>
              {copy.cpu_threads_label}
            </label>
            <input
              id="compute-cpu-threads"
              type="number"
              name="cpu_threads"
              min={limits.cpu_threads.min}
              max={limits.cpu_threads.max}
              value={threadsDraft}
              disabled={busy}
              aria-describedby={copy.cpu_threads_help ? "compute-cpu-threads-help" : undefined}
              onChange={(e) => setThreadsDraft(e.target.value)}
              onBlur={commitLimits}
              onKeyDown={onLimitKeyDown}
            />
            {copy.cpu_threads_help && (
              <span id="compute-cpu-threads-help" className={styles.help}>
                {copy.cpu_threads_help}
              </span>
            )}
          </div>

          <div className={styles.field}>
            <label htmlFor="compute-vram-headroom" className={styles.fieldLabel}>
              {copy.vram_label}
            </label>
            <input
              id="compute-vram-headroom"
              type="number"
              name="vram_headroom_mb"
              min={limits.vram_headroom_mb.min ?? 0}
              max={limits.vram_headroom_mb.max}
              step={limits.vram_headroom_mb.step ?? 256}
              value={vramDraft}
              disabled={busy || !limits.vram_enabled}
              aria-describedby={copy.vram_help ? "compute-vram-headroom-help" : undefined}
              onChange={(e) => setVramDraft(e.target.value)}
              onBlur={commitLimits}
              onKeyDown={onLimitKeyDown}
            />
            {copy.vram_help && (
              <span id="compute-vram-headroom-help" className={styles.help}>
                {copy.vram_help}
              </span>
            )}
            {!limits.vram_enabled && hardware.gpu_reason_text && (
              <span className={styles.reason}>{hardware.gpu_reason_text}</span>
            )}
          </div>
        </div>
      </div>

      <label className={styles.row}>
        <input
          type="checkbox"
          checked={settings.sampling}
          disabled={busy}
          onChange={(e) => {
            const nums = currentNumbers();
            void push({
              mode: settings.mode,
              slots: settings.slots,
              cpu_threads: nums.cpu_threads,
              vram_headroom_mb: nums.vram_headroom_mb,
              sampling: e.target.checked,
            });
          }}
        />
        <span>
          <strong>{copy.sampling_label}</strong>
          {copy.sampling_help && <span className={`muted ${styles.slotDetail}`}>{copy.sampling_help}</span>}
        </span>
      </label>

      <div className={styles.actions}>
        <button
          type="button"
          className={styles.resetBtn}
          disabled={busy}
          onClick={() => void onReset()}
        >
          {copy.reset}
        </button>
      </div>
    </section>
  );
}
