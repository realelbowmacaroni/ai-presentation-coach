"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { ProfileCards } from "../../components/profile";
import { STATUS_LABEL, STATUS_PLAIN, TIER_LABEL, TIER_PLAIN } from "../../components/profile/ProfileCard";
import { summarize } from "../../components/profile/summarize";
import { Timeline, fmtTime } from "../../components/timeline";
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

/** M3 never reaches the UI, so the card helpers carry no tooltip for it. */
const M3_HELP = "M3: known to be unreliable, so it is blocked and never shown here.";

function capitalize(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

function scrollToMetric(metric: string) {
  document.getElementById(`metric-${metric}`)?.scrollIntoView?.({ behavior: "smooth", block: "start" });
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

export default function ReportView({ report, caveats, mediaUrl }: ReportViewProps) {
  const video = useRef<HTMLVideoElement>(null);
  const [allNotes, setAllNotes] = useState(false);
  const [mediaOk, setMediaOk] = useState(!!mediaUrl);
  const [now, setNow] = useState<number | undefined>(undefined);
  const [mediaDur, setMediaDur] = useState(0);
  const duration = Math.max(inferDuration(report), mediaDur);
  const isDeck = report.talk_type === "deck";
  const hasDeckEvents = report.events.some((e) => DECK_METRICS.includes(e.metric));
  const tiles = useMemo(() => toTiles(summarize(report.events, duration)), [report.events, duration]);
  const length = talkLength(report.events);

  function seek(t: number) {
    setNow(t);
    const v = video.current;
    if (v) {
      v.currentTime = t;
      void v.play?.()?.catch?.(() => {});
    }
    document.getElementById("timeline-section")?.scrollIntoView?.({ behavior: "smooth" });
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
            Save as PDF
          </button>
          <button type="button" onClick={() => downloadJson(report)}>
            Download JSON
          </button>
        </div>
      </section>

      <details className={styles.howTo} data-testid="legend">
        <summary>How to read this profile</summary>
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

      {tiles.length > 0 && (
        <section id="measurement-tiles" aria-labelledby="tiles-h">
          <div className={styles.tilesHead}>
            <h2 id="tiles-h">Measurements</h2>
            <span className="muted" data-print-hide>
              Select one to look closer
            </span>
          </div>
          <ul className={styles.tiles}>
            {tiles.map((t) => (
              <li key={t.metric}>
                <button
                  type="button"
                  className={styles.tile}
                  data-testid={`tile-${t.metric}`}
                  onClick={() => scrollToMetric(t.metric)}
                >
                  <span className={styles.tileKey}>
                    <span className={styles.tileLabel}>{t.label}</span>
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
        </section>
      )}

      <section id="timeline-section" className={styles.panel} aria-labelledby="timeline-h">
        <h2 id="timeline-h">Timeline</h2>
        {mediaUrl && mediaOk ? (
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
          <p className="muted">
            The video is not available here (it is deleted after measuring unless you chose to keep it), so selecting an event highlights a time instead of playing it.
            {now !== undefined && <> Selected time: {fmtTime(now)}.</>}
          </p>
        )}
        <Timeline events={report.events} durationS={duration} onSeek={seek} currentTime={now} />
      </section>

      <section id="measurements">
        <ProfileCards
          events={report.events}
          caveats={caveats}
          durationS={duration}
          omit={DECK_METRICS}
        />
      </section>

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

      {report.observations.length > 0 && (
        <section id="observations" className={styles.aiPanel} aria-labelledby="obs-h">
          <h2 id="obs-h">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 8V4H8" />
              <rect width="16" height="12" x="4" y="8" rx="2" />
              <path d="M2 14h2" />
              <path d="M20 14h2" />
              <path d="M15 13v2" />
              <path d="M9 13v2" />
            </svg>
            Notes
          </h2>
          <p className={styles.aiTag}>{report.ai_tag ?? AI_TAG}</p>
          <ul className={styles.obs}>
            {report.observations.map((o, i) => (
              <li
                key={`${o.area}-${i}`}
                className={`${styles.aiItem} ${!allNotes && i >= NOTES_SHOWN ? styles.collapsed : ""}`}
              >
                <span className="muted">{o.area.replace(/_/g, " ")}</span>{" "}
                <button type="button" className={styles.ts} onClick={() => seek(o.t_start)}>
                  {fmtTime(o.t_start)}
                </button>
                <p>{o.text}</p>
                <blockquote>&ldquo;{o.quote}&rdquo;</blockquote>
              </li>
            ))}
          </ul>
          {report.observations.length > NOTES_SHOWN && (
            <p className={styles.moreNotes} data-print-hide>
              <button type="button" className="linkish" onClick={() => setAllNotes((v) => !v)} aria-expanded={allNotes}>
                {allNotes ? "Show fewer notes" : `Show all ${report.observations.length} notes`}
              </button>
            </p>
          )}
        </section>
      )}

      <section id="not-assessed" className={`card ${styles.notAssessed}`} aria-labelledby="na-h">
        <h2 id="na-h">What we did not assess</h2>
        <ul>
          {report.what_we_did_not_assess.map((n) => (
            <li key={n}>{manifestText(n)}</li>
          ))}
        </ul>
      </section>

      <div className={styles.again} data-print-hide>
        <Link href="/consent/" className="pill">
          Upload another talk
        </Link>
      </div>
    </div>
  );
}
