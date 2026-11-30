import IntakeForm from "./IntakeForm";
import styles from "./intake.module.css";

export default function IntakePage() {
  return (
    <main className={styles.page}>
      <p className={styles.eyebrow}>New upload</p>
      <h1>Tell us about this practice</h1>
      <p className="muted">This produces a descriptive profile of your talk. There is no overall score.</p>
      <IntakeForm />
    </main>
  );
}
