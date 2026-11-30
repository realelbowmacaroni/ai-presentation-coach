"use client";

import { useRef, useState } from "react";
import { ProfileCards } from "../../components/profile";
import { STATUS_LABEL, STATUS_PLAIN, TIER_LABEL, TIER_PLAIN } from "../../components/profile/ProfileCard";
import { Timeline, fmtTime } from "../../components/timeline";
import { AI_TAG, inferDuration, manifestText } from "./payload";
import type { ReportPayload } from "./payload";
import styles from "./report.module.css";

export interface ReportViewProps {
  report: ReportPayload;
  /** Caveat text by caveat key, supplied by the API. */
  caveats?: Record<string, string>;
  /** Playable media for the session, if the video was kept. */
  mediaUrl?: string;
}

const DECK_METRICS = ["D1", "D2"];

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

export default function ReportView({ report, caveats, mediaUrl }: ReportViewProps) {
  const video = useRef<HTMLVideoElement>(null);
  const [mediaOk, setMediaOk] = useState(!!mediaUrl);
  const [now, setNow] = useState<number | undefined>(undefined);
  const [mediaDur, setMediaDur] = useState(0);
  const duration = Math.max(inferDuration(report), mediaDur);
  const isDeck = report.talk_type === "deck";
  const hasDeckEvents = report.events.some((e) => DECK_METRICS.includes(e.metric));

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
      <section>
        <h1>Practice profile</h1>
        <p className="note">
          <strong>This is a practice profile, not a grade. There is no overall score.</strong>
        </p>
        <aside className={styles.legend} aria-labelledby="legend-h" data-testid="legend">
          <h2 id="legend-h">How to read this profile</h2>
          <p>
            Each card says what was measured in your talk, then what research says about it, then
            leaves the decision to you.
          </p>
          <ul>
            {["E1", "E2", "E3", "E4"].map((k) => (
              <li key={k}>
                {TIER_LABEL[k]} ({k}): {TIER_PLAIN[k]}
              </li>
            ))}
            <li>
              {STATUS_LABEL.M2} (M2): {STATUS_PLAIN.M2}
            </li>
            <li>
              Measured: a direct count or timing from your recording. Experimental: an early
              measurement that is less settled; treat it as a rough description, not a finding.
            </li>
          </ul>
        </aside>
        <dl className={styles.facts}>
          <dt>Talk type</dt>
          <dd>{isDeck ? "Deck" : "Voice-only"}</dd>
          <dt>Setting</dt>
          <dd>{report.context}</dd>
          <dt>Pipeline version</dt>
          <dd>{report.pipeline_version}</dd>
        </dl>
        <div className={styles.actions} data-print-hide>
          <button type="button" onClick={() => window.print()}>
            Save as PDF
          </button>
          <button type="button" onClick={() => downloadJson(report)}>
            Download JSON
          </button>
        </div>
      </section>

      <section id="timeline-section" aria-labelledby="timeline-h">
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
            The video was not kept, so selecting an event highlights a time instead of playing it.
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

      <section id="track-a" aria-labelledby="track-a-h">
        <h2 id="track-a-h">Track A: static deck</h2>
        {isDeck ? (
          hasDeckEvents ? (
            <ProfileCards events={report.events} caveats={caveats} only={DECK_METRICS} />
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
        <section id="observations" aria-labelledby="obs-h">
          <h2 id="obs-h">Observations</h2>
          <p className={styles.aiTag}>{report.ai_tag ?? AI_TAG}</p>
          <ul className={styles.obs}>
            {report.observations.map((o, i) => (
              <li key={`${o.area}-${i}`} className="card">
                <span className="muted">{o.area.replace(/_/g, " ")}</span>{" "}
                <button type="button" className={styles.ts} onClick={() => seek(o.t_start)}>
                  {fmtTime(o.t_start)}
                </button>
                <p>{o.text}</p>
                <blockquote>&ldquo;{o.quote}&rdquo;</blockquote>
              </li>
            ))}
          </ul>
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
    </div>
  );
}
