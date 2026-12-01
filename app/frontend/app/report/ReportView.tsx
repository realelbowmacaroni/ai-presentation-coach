"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import ReportIcon, { METRIC_ICON } from "../../components/icons/ReportIcon";
import { ProfileCards } from "../../components/profile";
import {
  STATUS_LABEL,
  STATUS_PLAIN,
  TIER_LABEL,
  TIER_PLAIN,
  YOUR_CALL,
} from "../../components/profile/ProfileCard";
import { summarize } from "../../components/profile/summarize";
import type { Summary } from "../../components/profile/summarize";
import { Timeline, fmtRange, fmtTime } from "../../components/timeline";
import { magnitude } from "../../components/timeline/labels";
import { AI_TAG, inferDuration, manifestText } from "./payload";
import type { ReportPayload } from "./payload";
import styles from "./report.module.css";
import { talkLength, toTiles } from "./tiles";

export interface ReportViewProps {
  report: ReportPayload;
  /** Caveat text by caveat key, supplied by the API. */
  caveats?: Record<string, string>;
  /** Playable media for the session, if the video was kept. */
  mediaUrl?: string;
}

const DECK_METRICS = ["D1", "D2", "D3", "D1b"];

/** Per-slide static PDF measurements: one value per slide, with no moment in the talk (the analyzer stamps them 0:00). */
const STATIC_SLIDE_METRICS: Record<string, string> = { D1a: "Slide clutter", D1c: "Slide contrast" };

type Ev = ReportPayload["events"][number];

function isNum(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

/**
 * Events the timeline may draw. Static per-slide PDF values have no time, and a Facing row is drawn
 * only when head direction was actually measured (no line for "Not measured").
 */
export function timelineEvents(events: Ev[]): Ev[] {
  const facingSummary = events.find((e) => e.metric === "B3" && e.value?.kind === "summary");
  const facingMeasured = !facingSummary || isNum(facingSummary.value?.facing_share);
  return events.filter((e) => {
    if (e.metric in STATIC_SLIDE_METRICS) return false;
    if (e.metric === "B3") return facingMeasured && (e.value?.kind === "summary" || isNum(e.value?.facing_share));
    return true;
  });
}

/**
 * Plain names for the static slide cards, and a filler count read from the summary row when no
 * timed filler events exist (the generic card would otherwise count the summary row itself as one).
 */
export function plainSummaries(summaries: Summary[], events: Ev[]): Summary[] {
  return summaries.map((s) => {
    if (s.metric in STATIC_SLIDE_METRICS) {
      const n = events.filter((e) => e.metric === s.metric).length;
      return {
        ...s,
        title: STATIC_SLIDE_METRICS[s.metric],
        headline: `${n} ${n === 1 ? "slide" : "slides"} measured`,
        text: `${n} ${n === 1 ? "slide was" : "slides were"} measured from your PDF. These are per-slide values, not moments in the talk.`,
      };
    }
    if (s.metric === "S3") {
      const own = events.filter((e) => e.metric === "S3");
      if (own.length > 0 && own.every((e) => e.value?.kind === "summary")) {
        const c = own[0].value?.count;
        const n = isNum(c) ? c : 0;
        const noun = `${n} filler ${n === 1 ? "word" : "words"}`;
        return { ...s, headline: noun, text: `${noun} ${n === 1 ? "was" : "were"} counted.` };
      }
    }
    return s;
  });
}

/** A manifest line as plain text: a trailing raw reason code such as "(upper_body_not_present)" is dropped. */
export function plainManifest(entry: string): string {
  return manifestText(entry.replace(/\s*\(\s*[a-z0-9]+(?:_[a-z0-9]+)+\s*\)/g, ""));
}

/** M3 never reaches the UI, so the card helpers carry no tooltip for it. */
const M3_HELP = "M3: known to be unreliable, so it is blocked and never shown here.";

function capitalize(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

/** Save the firewall-projected payload the page already shows (no shadow ratings, no M3). */
function downloadJson(report: ReportPayload) {
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `practice-profile-${report.session_id ?? "session"}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Notes shown before "Show all". */
const NOTES_SHOWN = 3;

/** A small line of the metric's timed values, when it has a few. Purely descriptive: no target line. */
function Spark({ events, metric }: { events: ReportPayload["events"]; metric: string }) {
  const pts = events
    .filter((e) => e.metric === metric && e.value?.kind !== "summary")
    .map((e) => ({ t: (e.t_start + e.t_end) / 2, m: magnitude(e) }))
    .filter((p): p is { t: number; m: number } => p.m !== null)
    .sort((a, b) => a.t - b.t);
  if (pts.length < 3) return null;
  const t0 = pts[0].t;
  const t1 = pts[pts.length - 1].t || t0 + 1;
  const lo = Math.min(...pts.map((p) => p.m));
  const hi = Math.max(...pts.map((p) => p.m));
  const x = (t: number) => ((t - t0) / (t1 - t0 || 1)) * 100;
  const y = (m: number) => (hi > lo ? 90 - ((m - lo) / (hi - lo)) * 80 : 50);
  return (
    <svg className={styles.spark} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <polyline
        fill="none"
        vectorEffect="non-scaling-stroke"
        points={pts.map((p) => `${x(p.t)},${y(p.m)}`).join(" ")}
      />
    </svg>
  );
}

function Spotlight({
  summary,
  caveat,
  events,
}: {
  summary: Summary;
  caveat?: string;
  events: ReportPayload["events"];
}) {
  const experimental = summary.display === "experimental";
  return (
    <section
      className={styles.spot}
      id="metric-spotlight"
      data-metric={summary.metric}
      aria-labelledby="spot-h"
      aria-live="polite"
    >
      <h2 id="spot-h" className={styles.spotKey}>
        <ReportIcon name={METRIC_ICON[summary.metric] ?? ""} size={16} /> {summary.title}
      </h2>
      <div className={styles.pbs}>
        <abbr className={`${styles.pb} ${experimental ? styles.pbExp : ""}`} title={TIER_PLAIN[summary.tier] ?? summary.tier}>
          {TIER_LABEL[summary.tier] && <>{TIER_LABEL[summary.tier]} · </>}
          <code>{summary.tier}</code>
        </abbr>
        <abbr className={`${styles.pb} ${styles.pbStatus}`} title={STATUS_PLAIN[summary.status] ?? summary.status}>
          {STATUS_LABEL[summary.status] && <>{STATUS_LABEL[summary.status]} · </>}
          <code>{summary.status}</code>
        </abbr>
        {experimental && <span className={`${styles.pb} ${styles.pbExp}`}>Experimental</span>}
      </div>
      <p className={styles.big}>{summary.headline}</p>
      <Spark events={events} metric={summary.metric} />
      <p>{summary.text}</p>
      {caveat && <p className={styles.cav}>{caveat}</p>}
      {!/your call/i.test(caveat ?? "") && <p className="muted">{YOUR_CALL}</p>}
    </section>
  );
}

export default function ReportView({ report, caveats = {}, mediaUrl }: ReportViewProps) {
  const video = useRef<HTMLVideoElement>(null);
  const [allNotes, setAllNotes] = useState(false);
  const [mediaOk, setMediaOk] = useState(!!mediaUrl);
  const [now, setNow] = useState<number | undefined>(undefined);
  const [mediaDur, setMediaDur] = useState(0);
  const duration = Math.max(inferDuration(report), mediaDur);
  const isDeck = report.talk_type === "deck";
  const hasDeckEvents = report.events.some((e) => DECK_METRICS.includes(e.metric));
  const summaries = useMemo(
    () => plainSummaries(summarize(report.events, duration), report.events),
    [report.events, duration],
  );
  const timed = useMemo(() => timelineEvents(report.events), [report.events]);
  const tiles = useMemo(() => toTiles(summaries), [summaries]);
  const [picked, setPicked] = useState<string | null>(null);
  const spot = summaries.find((s) => s.metric === picked) ?? summaries[0];
  const length = talkLength(report.events);
  const hasVideo = Boolean(mediaUrl && mediaOk);
  // Notes in time order, so the numbered timeline markers and the list read the same way.
  const observations = useMemo(
    () => [...report.observations].sort((a, b) => a.t_start - b.t_start),
    [report.observations],
  );
  const notes = observations.map((o) => ({ t: o.t_start, label: o.area.replace(/_/g, " ") }));
  // The checklist only renders with its config labels (parsePayload drops it otherwise).
  const chkLabels = report.checklist_labels;
  const checklist = chkLabels ? report.checklist : [];
  // One timeline marker per claim timestamp, numbered by item to match the list under Measurements.
  const checkMarks = useMemo(
    () =>
      chkLabels
        ? report.checklist.flatMap((c, i) =>
            c.claim_timestamps.map((t) => ({
              t,
              n: i + 1,
              met: c.met,
              label: `${c.criterion} (${c.met ? chkLabels.observed : chkLabels.not_observed})`,
            })),
          )
        : [],
    [report.checklist, chkLabels],
  );

  function seek(t: number) {
    setNow(t);
    const v = video.current;
    if (v) {
      v.currentTime = t;
      void v.play?.()?.catch?.(() => {});
    }
    document.getElementById("timeline-section")?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }

  function pick(metric: string) {
    setPicked(metric);
    document.getElementById("metric-spotlight")?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }

  return (
    <div className={styles.report}>
      <section className={styles.header} aria-labelledby="profile-h">
        <div className={styles.headMain}>
          <h1 id="profile-h">Practice profile</h1>
          <ul className={styles.chips} aria-label="About this session" data-testid="report-chips">
            <li className={styles.chipStrong}>Not a grade · no overall score</li>
            {report.context && <li>{capitalize(report.context)}</li>}
            <li>{isDeck ? "Slides" : "No slides"}</li>
            {length && <li title="Talk length">{length}</li>}
            <li className={styles.chipMuted} title="Pipeline version">
              Pipeline {report.pipeline_version}
            </li>
          </ul>
        </div>
        <div className={styles.actions} data-print-hide>
          <button type="button" onClick={() => window.print()}>
            <ReportIcon name="printer" size={15} />
            Save as PDF
          </button>
          <button type="button" onClick={() => downloadJson(report)}>
            <ReportIcon name="download" size={15} />
            Download JSON
          </button>
        </div>
      </section>

      <details className={styles.howTo} data-testid="legend">
        <summary>
          <ReportIcon name="info" size={16} />
          How to read this profile
        </summary>
        <p>
          Each measurement carries two badges. The first (E1 to E4) says how strong the research behind it is; the
          second (M1 to M3) says whether this tool&apos;s measurement has been checked locally. Each card says what was
          measured in your talk, then what research says about it, then leaves the decision to you.
        </p>
        <ul>
          {["E1", "E2", "E3", "E4"].map((k) => (
            <li key={k}>
              {TIER_LABEL[k]} ({k}): {TIER_PLAIN[k]}
            </li>
          ))}
          {["M1", "M2"].map((k) => (
            <li key={k}>
              {STATUS_LABEL[k]} ({k}): {STATUS_PLAIN[k]}
            </li>
          ))}
          <li>{M3_HELP}</li>
          <li>
            Measured: a direct count or timing from your recording. Experimental: an early measurement that is less
            settled; treat it as a rough description, not a finding.
          </li>
        </ul>
      </details>

      <section id="timeline-section" className={styles.strip} aria-labelledby="timeline-h">
        <h2 id="timeline-h" className="visually-hidden">
          Timeline
        </h2>
        {hasVideo ? (
          <video
            ref={video}
            className={styles.video}
            controls
            preload="metadata"
            src={mediaUrl}
            onError={() => setMediaOk(false)}
            onLoadedMetadata={(e) => setMediaDur(e.currentTarget.duration || 0)}
            onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)}
          />
        ) : (
          <div className={styles.player} data-print-hide>
            <b>{fmtTime(now ?? 0)}</b>
            <span>/ {fmtTime(duration)} · video not kept</span>
          </div>
        )}
        <Timeline
          events={timed}
          durationS={duration}
          onSeek={seek}
          currentTime={now}
          notes={notes}
          checklist={checkMarks}
        />
        {!hasVideo && (
          <p className={styles.selLine} data-print-hide>
            {now !== undefined ? (
              <>
                <strong>{fmtTime(now)}</strong> selected.{" "}
              </>
            ) : (
              "Select anything on the timeline. "
            )}
            The video is not available here (it is deleted after measuring unless you chose to keep it), so selecting
            an event highlights a time instead of playing it.
          </p>
        )}
      </section>

      {(tiles.length > 0 || checklist.length > 0 || report.unevaluated_checklist.length > 0) && (
        <section id="measurement-tiles" aria-labelledby="tiles-h">
          <div className={styles.tilesHead}>
            <h2 id="tiles-h">Measurements</h2>
            {tiles.length > 0 && (
              <span className="muted" data-print-hide>
                Select one to look closer
              </span>
            )}
          </div>
          {tiles.length > 0 && (
            <ul className={styles.tiles}>
              {tiles.map((t) => (
                <li key={t.metric}>
                  <button
                    type="button"
                    className={styles.tile}
                    data-testid={`tile-${t.metric}`}
                    aria-pressed={spot?.metric === t.metric}
                    onClick={() => pick(t.metric)}
                  >
                    <span className={styles.tileKey}>
                      <span className={styles.tileLabel}>
                        <ReportIcon name={METRIC_ICON[t.metric] ?? ""} size={15} />
                        {t.label}
                      </span>
                      <span className={styles.tileBadges}>
                        <abbr
                          className={`badge ${t.experimental ? "badge-experimental" : "badge-measured"}`}
                          title={TIER_PLAIN[t.tier] ?? t.tier}
                        >
                          {t.tier}
                        </abbr>
                        <abbr className="badge" title={STATUS_PLAIN[t.status] ?? t.status}>
                          {t.status}
                        </abbr>
                      </span>
                    </span>
                    <span className={styles.tileValue}>
                      {t.value}
                      {t.unit && <small>{t.unit}</small>}
                    </span>
                    <span className={styles.tileSub}>{t.sub}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {report.unevaluated_checklist.length > 0 && chkLabels && (
            <section id="checklist" className={styles.checklist} aria-labelledby="chk-h">
              <h3 id="chk-h">{chkLabels.heading}</h3>
              <p>{report.checklist_note}</p>
              <ol className={styles.obs}>
                {report.unevaluated_checklist.map((c, i) => (
                  <li key={`${c}-${i}`} className={styles.aiItem} data-testid="checklist-own-item">
                    <span className={styles.chkNum} aria-hidden="true">
                      {i + 1}
                    </span>
                    <p>{c}</p>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {checklist.length > 0 && chkLabels && (
            <section id="checklist" className={styles.checklist} aria-labelledby="chk-h">
              <h3 id="chk-h">{chkLabels.heading}</h3>
              <p className={styles.aiTag}>{report.ai_tag ?? AI_TAG}</p>
              <ol className={styles.obs}>
                {checklist.map((c, i) => (
                  <li key={`${c.criterion}-${i}`} className={styles.aiItem} data-testid="checklist-item">
                    <span className={styles.chkNum} aria-hidden="true">
                      {i + 1}
                    </span>
                    <p>{c.criterion}</p>
                    <span className={styles.chkLabel}>{c.met ? chkLabels.observed : chkLabels.not_observed}</span>
                    {c.claim_timestamps.map((t, j) => (
                      <button key={`${t}-${j}`} type="button" className={styles.ts} onClick={() => seek(t)}>
                        {fmtTime(t)}
                      </button>
                    ))}
                  </li>
                ))}
              </ol>
            </section>
          )}
        </section>
      )}

      <div className={styles.split}>
        {spot && (
          <Spotlight
            summary={spot}
            caveat={spot.caveatKey ? caveats[spot.caveatKey] : undefined}
            events={report.events}
          />
        )}

        {observations.length > 0 && (
          <section id="observations" className={styles.aiPanel} aria-labelledby="obs-h">
            <h2 id="obs-h">
              <ReportIcon name="bot" size={18} />
              Notes
            </h2>
            <p className={styles.aiTag}>{report.ai_tag ?? AI_TAG}</p>
            <ol className={styles.obs}>
              {observations.map((o, i) => (
                <li
                  key={`${o.area}-${i}`}
                  className={`${styles.aiItem} ${!allNotes && i >= NOTES_SHOWN ? styles.collapsed : ""}`}
                >
                  <button type="button" className={styles.ts} onClick={() => seek(o.t_start)}>
                    {fmtRange(o.t_start, o.t_end)}
                  </button>{" "}
                  <b className={styles.area}>{capitalize(o.area.replace(/_/g, " "))}</b>
                  <p>{o.text}</p>
                  <blockquote>&ldquo;{o.quote}&rdquo;</blockquote>
                </li>
              ))}
            </ol>
            {observations.length > NOTES_SHOWN && (
              <p className={styles.moreNotes} data-print-hide>
                <button type="button" className="linkish" onClick={() => setAllNotes((v) => !v)} aria-expanded={allNotes}>
                  {allNotes ? "Show fewer notes" : `Show all ${observations.length} notes`}
                </button>
              </p>
            )}
          </section>
        )}
      </div>

      {/* Paper copy (Save as PDF): every measurement card, not just the one in the spotlight. */}
      <section id="measurements" className={styles.printOnly} aria-label="All measurements">
        <ProfileCards events={report.events} caveats={caveats} durationS={duration} omit={DECK_METRICS} />
      </section>

      <div className={styles.foot}>
        <section id="slides" aria-labelledby="slides-h">
          <h2 id="slides-h">Slides</h2>
          {isDeck ? (
            hasDeckEvents ? (
              <ProfileCards
                events={report.events}
                caveats={caveats}
                only={DECK_METRICS}
                groupLabels={{ measured: "Measured on your slides", experimental: "Experimental slide measurements" }}
              />
            ) : (
              <p className="muted">No slide measurements were reported for this deck.</p>
            )
          ) : (
            <p className="muted" data-testid="drop-pdf-hint">
              Drop a PDF of your slides with your next upload to see a separate slide card. It is optional.
            </p>
          )}
        </section>

        <section id="not-assessed" className={styles.notAssessed} aria-labelledby="na-h">
          <h2 id="na-h">What we did not assess</h2>
          <ul>
            {report.what_we_did_not_assess.map((n) => (
              <li key={n}>{plainManifest(n)}</li>
            ))}
          </ul>
        </section>
      </div>

      <div className={styles.again} data-print-hide>
        <Link href="/consent/" className="pill">
          <ReportIcon name="upload" size={16} />
          Upload another talk
        </Link>
      </div>
    </div>
  );
}
