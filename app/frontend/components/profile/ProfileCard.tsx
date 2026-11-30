import type { Summary } from "./summarize";
import styles from "./profile.module.css";

/** Badge tooltips: what the evidence tier and measurement status mean (spec section 3.2). */
export const TIER_HELP: Record<string, string> = {
  E1: "E1: strong controlled or causal evidence.",
  E2: "E2: correlational or observational evidence.",
  E3: "E3: a design or learning principle, with context caveats.",
  E4: "E4: contested or descriptive-only evidence.",
};
export const STATUS_HELP: Record<string, string> = {
  M1: "M1: validated on our pilot set.",
  M2: "M2: implemented, not yet validated.",
};

/** Short plain-language badge labels; the code stays beside them for reference. */
export const TIER_LABEL: Record<string, string> = {
  E1: "Controlled-study evidence",
  E2: "Correlational evidence",
  E3: "Design principle",
  E4: "Contested or descriptive evidence",
};
export const STATUS_LABEL: Record<string, string> = {
  M1: "Checked against human raters",
  M2: "Not yet checked against human raters",
};

/** Section 3.7 closing line: leaves the choice with the speaker. */
export const YOUR_CALL = "Whether it matters for your audience is your call.";

export interface ProfileCardProps {
  summary: Summary;
  /** Research-context caveat text supplied by the API, looked up by caveat key. */
  caveat?: string;
}

export default function ProfileCard({ summary, caveat }: ProfileCardProps) {
  const { metric, title, headline, text, tier, status, display } = summary;
  const experimental = display === "experimental";
  return (
    <article className={`card ${styles.card}`} id={`metric-${metric}`} data-metric={metric}>
      <header className={styles.head}>
        <h3>{title}</h3>
        <span className={styles.badges}>
          <abbr
            className={`badge ${experimental ? "badge-experimental" : "badge-measured"}`}
            title={TIER_HELP[tier] ?? tier}
          >
            {TIER_LABEL[tier] && <>{TIER_LABEL[tier]} &middot; </>}
            <span className={styles.code}>{tier}</span>
          </abbr>
          <abbr className="badge" title={STATUS_HELP[status] ?? status} data-testid="status-badge">
            {STATUS_LABEL[status] && <>{STATUS_LABEL[status]} &middot; </>}
            <span className={styles.code}>{status}</span>
          </abbr>
        </span>
      </header>
      <p className={styles.value}>{headline}</p>
      <p>{text}</p>
      {caveat && <p className="caveat">{caveat}</p>}
      {!caveat?.includes(YOUR_CALL) && <p className="muted">{YOUR_CALL}</p>}
    </article>
  );
}
