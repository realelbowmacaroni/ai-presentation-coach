"use client";

import type { CounterStats, RunDetailsCopy, RunMeta } from "./payload";
import styles from "./run-details.module.css";

export interface RunDetailsProps {
  meta?: RunMeta | null;
  copy?: RunDetailsCopy | null;
}

function fmtStat(stat: CounterStats | null | undefined, notAvailable: string): string {
  if (!stat || typeof stat.mean !== "number" || typeof stat.peak !== "number") {
    return notAvailable;
  }
  return `${stat.mean} / ${stat.peak}`;
}

function fmtSeconds(seconds: number): string {
  return Number.isFinite(seconds) ? `${seconds}` : "0";
}

export default function RunDetails({ meta, copy }: RunDetailsProps) {
  if (!meta || !copy?.copy) return null;

  const text = copy.copy;
  const stageLabels = copy.stages ?? {};
  const aiStepLabels = copy.ai_steps ?? {};
  const outcomeLabels = copy.outcomes ?? {};
  const slotLabels = copy.slots ?? {};
  const sampled = Boolean(meta.hardware?.sampled);
  const devices = Object.entries(meta.devices ?? {});
  const fallbacks = Array.isArray(meta.fallbacks) ? meta.fallbacks : [];
  const stages = Array.isArray(meta.stages) ? meta.stages : [];
  const aiSteps = Array.isArray(meta.ai_steps) ? meta.ai_steps : [];

  return (
    <details className={styles.panel} data-testid="run-details">
      <summary className={styles.summary}>
        <span>{text.title}</span>
        <span className={styles.totalBadge}>
          {text.total}: {fmtSeconds(meta.total_seconds)} s
        </span>
      </summary>

      <div className={styles.body}>
        {text.intro && <p className={styles.intro}>{text.intro}</p>}

        {fallbacks.length > 0 && (
          <div className={styles.fallbackBox} data-testid="run-details-fallbacks">
            <h3>{text.fallback_title}</h3>
            <ul>
              {fallbacks.map((fb, i) => (
                <li key={`${fb.slot}-${i}`}>{fb.text}</li>
              ))}
            </ul>
          </div>
        )}

        {devices.length > 0 && (
          <div className={styles.block} data-testid="run-details-devices">
            <h3>{text.devices_title}</h3>
            <ul className={styles.deviceList}>
              {devices.map(([slotId, info]) => (
                <li key={slotId}>
                  <strong>{slotLabels[slotId] ?? slotId}:</strong> {info.device_class}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className={styles.block} data-testid="run-details-stages">
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">{text.stage_col}</th>
                  <th scope="col">{text.time_col}</th>
                  {sampled && (
                    <>
                      <th scope="col">{text.cpu_col}</th>
                      <th scope="col">{text.ram_col}</th>
                      <th scope="col">{text.gpu_col}</th>
                      <th scope="col">{text.vram_col}</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {stages.map((s) => (
                  <tr key={s.stage}>
                    <td>{stageLabels[s.stage] ?? s.stage}</td>
                    <td>{fmtSeconds(s.seconds)}</td>
                    {sampled && (
                      <>
                        <td>{fmtStat(s.hardware?.cpu_percent, text.not_available)}</td>
                        <td>{fmtStat(s.hardware?.ram_mb, text.not_available)}</td>
                        <td>{fmtStat(s.hardware?.gpu_percent, text.not_available)}</td>
                        <td>{fmtStat(s.hardware?.vram_mb, text.not_available)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td>{text.total}</td>
                  <td>{fmtSeconds(meta.total_seconds)}</td>
                  {sampled && (
                    <>
                      <td>{fmtStat(meta.hardware.cpu_percent, text.not_available)}</td>
                      <td>{fmtStat(meta.hardware.ram_mb, text.not_available)}</td>
                      <td>{fmtStat(meta.hardware.gpu_percent, text.not_available)}</td>
                      <td>{fmtStat(meta.hardware.vram_mb, text.not_available)}</td>
                    </>
                  )}
                </tr>
              </tfoot>
            </table>
          </div>
          {sampled ? (
            text.vram_note && <p className={styles.note}>{text.vram_note}</p>
          ) : (
            <p className={styles.note} data-testid="run-details-sampling-off">
              {text.sampling_off}
            </p>
          )}
        </div>

        {aiSteps.length > 0 && (
          <div className={styles.block} data-testid="run-details-ai">
            <h3>{text.ai_title}</h3>
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th scope="col">{text.ai_cols.step}</th>
                    <th scope="col">{text.ai_cols.provider}</th>
                    <th scope="col">{text.ai_cols.model}</th>
                    <th scope="col">{text.ai_cols.attempts}</th>
                    <th scope="col">{text.ai_cols.seconds}</th>
                    <th scope="col">{text.ai_cols.outcome}</th>
                  </tr>
                </thead>
                <tbody>
                  {aiSteps.map((a, i) => (
                    <tr key={`${a.step}-${i}`}>
                      <td>{aiStepLabels[a.step] ?? a.step}</td>
                      <td>{a.provider || text.not_available}</td>
                      <td>{a.model || text.not_available}</td>
                      <td>{a.attempts}</td>
                      <td>
                        {Array.isArray(a.seconds_per_attempt) && a.seconds_per_attempt.length > 0
                          ? a.seconds_per_attempt.map((sec) => `${sec} s`).join(", ")
                          : text.not_available}
                      </td>
                      <td>{outcomeLabels[a.outcome] ?? a.outcome}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </details>
  );
}
