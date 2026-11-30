"use client";

import { useEffect, useState } from "react";
import { getAiInfo } from "../lib/api";
import type { AiInfo } from "../lib/api";
import styles from "./ai.module.css";

function isAiInfo(raw: unknown): raw is AiInfo {
  if (typeof raw !== "object" || raw === null) return false;
  const o = raw as Record<string, unknown>;
  return (
    typeof o.title === "string" &&
    Array.isArray(o.lines) &&
    o.lines.every((l) => typeof l === "string") &&
    (o.provider_line === undefined || typeof o.provider_line === "string")
  );
}

export default function AiExplainer() {
  const [info, setInfo] = useState<AiInfo | null>(null);

  useEffect(() => {
    let live = true;
    getAiInfo()
      .then((raw) => live && setInfo(isAiInfo(raw) ? raw : null))
      .catch(() => live && setInfo(null));
    return () => {
      live = false;
    };
  }, []);

  // No copy of its own: if the API gives nothing usable, show nothing.
  if (!info) return null;

  return (
    <section className={styles.box} aria-labelledby="ai-explainer-h" data-testid="ai-explainer">
      <h2 id="ai-explainer-h">{info.title}</h2>
      <ul>
        {info.lines.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      {info.provider_line && <p className="muted">{info.provider_line}</p>}
    </section>
  );
}
