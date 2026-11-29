import IntakeForm from "./IntakeForm";

export default function IntakePage() {
  return (
    <main>
      <h1>Upload a practice talk</h1>
      <p className="note">
        This produces a descriptive profile of your talk. There is no overall score.
      </p>
      <IntakeForm />
    </main>
  );
}
