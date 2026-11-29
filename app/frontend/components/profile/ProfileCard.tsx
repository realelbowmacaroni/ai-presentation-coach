import type { Summary } from "./summarize";
import styles from "./profile.module.css";

/** Badge tooltips: what the evidence tier and measurement status mean. */
export const TIER_HELP: Record<string, string> = {
  E1: "E1: validated instrument or controlled experiment on presentations.",
  E2: "E2: predictive or correlational evidence against human ratings at scale.",
  E3: "E3: adjacent-field theory (measured learning, not persuasion).",
  E4: "E4: practitioner heuristics.",
};
export const STATUS_HELP: Record<string, string> = {
  M1: "M1: validated on our pilot set.",
  M2: "M2: implemented, not yet validated.",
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
            {tier}
          </abbr>
          <abbr className="badge" title={STATUS_HELP[status] ?? status} data-testid="status-badge">
            {status}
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
