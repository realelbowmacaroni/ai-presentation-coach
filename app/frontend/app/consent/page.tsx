"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import ConsentForm from "./ConsentForm";
import { FALLBACK_COPY, loadCopy } from "./copy";
import type { ConsentCopy } from "./copy";

export default function ConsentPage() {
  const router = useRouter();
  const [copy, setCopy] = useState<ConsentCopy>(FALLBACK_COPY);

  useEffect(() => {
    let live = true;
    loadCopy().then((c) => {
      if (live) setCopy(c);
    });
    return () => {
      live = false;
    };
  }, []);

  return (
    <main className="narrow">
      <p className="eyebrow">Before you upload</p>
      <h1>{copy.title}</h1>
      <ConsentForm
        copy={copy}
        onDone={() => {
          router.push("/intake/");
        }}
      />
    </main>
  );
}
