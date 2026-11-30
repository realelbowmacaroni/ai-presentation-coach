"use client";

import { useRouter } from "next/navigation";
import IntakeForm from "./IntakeForm";

export default function IntakePage() {
  const router = useRouter();
  return (
    <main>
      <h1>Upload a practice talk</h1>
      <p className="note">
        This produces a descriptive profile of your talk. There is no overall score.
      </p>
      <IntakeForm
        onDone={(id) => {
          router.push(`/report/?session=${encodeURIComponent(id)}`);
        }}
      />
    </main>
  );
}
