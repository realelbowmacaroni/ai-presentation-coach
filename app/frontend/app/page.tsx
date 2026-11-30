import Link from "next/link";
import { STATUS_HELP, TIER_HELP } from "../components/profile/ProfileCard";
import styles from "./home.module.css";

export default function Home() {
  return (
    <main>
      <h1>Presentation Coach</h1>
      <p className="muted">
        Produces a descriptive profile of a practice talk. There is no overall
        score.
      </p>
      <div className={styles.actions}>
        <Link href="/consent/" className={styles.start}>
          Start
        </Link>
        <Link href="/settings/" className={styles.secondary}>
          Settings (API key, Metrics-Only)
        </Link>
      </div>
      <h2>Badges in your report</h2>
      <p>
        Each measurement shows its research evidence tier (E1 to E4) and its
        local measurement status. Every measurement in this version has status
        M2. Hover a badge for its meaning.
      </p>
      <ul className={styles.labels}>
        {["E1", "E2", "E3", "E4"].map((tier) => (
          <li key={tier}>{TIER_HELP[tier]}</li>
        ))}
        <li>{STATUS_HELP.M2}</li>
      </ul>
    </main>
  );
}
