import ReportIcon from "../../components/icons/ReportIcon";
import type { Legend } from "./payload";
import { LANES } from "../../components/timeline/labels";
import type { TimelineEvent } from "../../components/timeline/labels";
import styles from "./legend.module.css";

/** Rows the timeline draws for these events, in the timeline's order (unknown metrics last). */
function rowKeys(events: TimelineEvent[], hasNotes: boolean, hasChecklist: boolean): string[] {
  const present = new Set(events.filter((e) => e.value?.kind !== "summary").map((e) => e.metric));
  const known = LANES.map((l) => l.metric).filter((m) => present.has(m));
  const other = [...present].filter((m) => !LANES.some((l) => l.metric === m)).sort();
  return [...(hasNotes ? ["notes"] : []), ...(hasChecklist ? ["checklist"] : []), ...known, ...other];
}

/**
 * Badge legend (E1 to E4, M1 to M3), always reachable at the top of the report.
 * All copy comes from the config through the report payload; this only lays it out.
 */
export function BadgeLegend({ legend }: { legend: Legend | null }) {
  if (!legend) return null;
  return (
    <details className={styles.legend} data-testid="legend">
      <summary>
        <ReportIcon name="info" size={16} />
        {legend.heading}
      </summary>
      <p>{legend.intro}</p>
      <h3>{legend.badges_heading}</h3>
      <ul>
        {Object.entries(legend.tiers).map(([k, v]) => (
          <li key={k}>
            {v.name} ({k}): {v.text}
          </li>
        ))}
        {Object.entries(legend.statuses).map(([k, v]) => (
          <li key={k}>
            {v.name} ({k}): {v.text}
          </li>
        ))}
        {Object.values(legend.display).map((v) => (
          <li key={v.name}>
            {v.name}: {v.text}
          </li>
        ))}
        <li>
          {legend.not_measured}: {legend.not_measured_text}
        </li>
      </ul>
    </details>
  );
}

/** Timeline legend: what each row shows, its unit, and what the marks mean. */
export function TimelineLegend({
  legend,
  events,
  hasNotes,
  hasChecklist,
}: {
  legend: Legend | null;
  events: TimelineEvent[];
  hasNotes: boolean;
  hasChecklist: boolean;
}) {
  if (!legend) return null;
  const laneKeys = rowKeys(events, hasNotes, hasChecklist);
  const t = legend.timeline;
  return (
    <details className={styles.legend} data-testid="timeline-legend" data-print-hide>
      <summary>
        <ReportIcon name="info" size={16} />
        {t.heading}
      </summary>
      <p>{t.intro}</p>
      <p>
        {t.time_axis.label}: {t.time_axis.unit}.
      </p>
      <h3>{t.lanes_heading}</h3>
      <ul>
        {laneKeys
          .filter((k) => t.lanes[k])
          .map((k) => (
            <li key={k}>
              <b>{t.lanes[k].label}</b> ({t.lanes[k].unit}): {t.lanes[k].shows}
            </li>
          ))}
      </ul>
      <h3>{t.marks_heading}</h3>
      <ul>
        {Object.entries(t.marks).map(([k, v]) => (
          <li key={k}>
            <b>{v.name}</b>: {v.text}
          </li>
        ))}
        <li>
          <b>{legend.not_measured}</b>: {legend.not_measured_text}
        </li>
      </ul>
    </details>
  );
}
