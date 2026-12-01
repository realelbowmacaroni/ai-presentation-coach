import type { Legend } from "../../app/report/payload";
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
  E1: "Tested in controlled studies",
  E2: "Linked in studies, cause not proven",
  E3: "Based on a learning principle",
  E4: "Research is mixed or only describes it",
};
export const STATUS_LABEL: Record<string, string> = {
  M1: "Checked against human raters",
  M2: "Not yet checked against human raters",
};

/** One-sentence everyday explanations: badge hover text and the report legend. */
export const TIER_PLAIN: Record<string, string> = {
  E1: "Experiments checked this directly.",
  E2: "Studies found it goes along with how talks are received, but did not show it causes the difference.",
  E3: "Comes from research on how people learn from slides and speech; how much it applies depends on your setting.",
  E4: "Researchers disagree, or the research only describes it, so there is no agreed right amount.",
};
export const STATUS_PLAIN: Record<string, string> = {
  M1: "We compared the app's results with people scoring the same talks.",
  M2: "The app measures this automatically; we have not yet compared its results with people scoring the same talks. Every measurement in this version is M2.",
};

/** Section 3.7 closing line: leaves the choice with the speaker. */
export const YOUR_CALL = "Whether it matters for your audience is your call.";

export interface ProfileCardProps {
  summary: Summary;
  /** Research-context caveat text supplied by the API, looked up by caveat key. */
  caveat?: string;
  /** Optional config legend; when present, badge labels and tooltips come from config (Decision D5). */
  legend?: Legend | null;
}

export default function ProfileCard({ summary, caveat, legend }: ProfileCardProps) {
  const { metric, title, headline, text, tier, status, display } = summary;
  const experimental = display === "experimental";
  const tierLabel = legend?.tiers[tier]?.name ?? TIER_LABEL[tier];
  const tierPlain = legend?.tiers[tier]?.text ?? TIER_PLAIN[tier] ?? tier;
  const statusLabel = legend?.statuses[status]?.name ?? STATUS_LABEL[status];
  const statusPlain = legend?.statuses[status]?.text ?? STATUS_PLAIN[status] ?? status;
  return (
    <article className={`card ${styles.card}`} id={`metric-${metric}`} data-metric={metric}>
      <header className={styles.head}>
        <h3>{title}</h3>
        <span className={styles.badges}>
          <abbr
            className={`badge ${experimental ? "badge-experimental" : "badge-measured"}`}
            title={tierPlain}
          >
            {tierLabel && <>{tierLabel} &middot; </>}
            <span className={styles.code}>{tier}</span>
          </abbr>
          <abbr className="badge" title={statusPlain} data-testid="status-badge">
            {statusLabel && <>{statusLabel} &middot; </>}
            <span className={styles.code}>{status}</span>
          </abbr>
        </span>
      </header>
      <p className={styles.value}>{headline}</p>
      <p>{text}</p>
      {caveat && <p className="caveat">{caveat}</p>}
      {!/your call/i.test(caveat ?? "") && <p className="muted">{YOUR_CALL}</p>}
    </article>
  );
}
