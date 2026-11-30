/**
 * Consent screen copy. The intended source is the backend config (task 1.D1, #15),
 * read through the API. Until that lands, FALLBACK_COPY carries the wording from
 * the working prototype so the screen is usable; loadCopy() prefers the API.
 */

export interface ConsentCopy {
  /** Version id of this wording, recorded with the consent. */
  version: string;
  title: string;
  acknowledge: string;
  egress: string;
  metricsOnlyLabel: string;
  metricsOnlyDetail: string;
  autoDelete: string;
  bans: string[];
  noClaims: string;
}

export const FALLBACK_COPY: ConsentCopy = {
  version: "prototype-1",
  title: "Consent and storage",
  acknowledge: "I have consent from the person recorded.",
  egress:
    "Unless you choose Metrics only, the transcript and metric summaries are sent to an AI model to write observations.",
  metricsOnlyLabel: "Metrics only (no AI or filler services)",
  metricsOnlyDetail: "One click turns off the AI and filler-detection services. The report shows measurements only. Note: the body-movement library (Google MediaPipe) sends Google usage statistics each time it runs, in every mode. This version cannot switch that off.",
  autoDelete:
    "By default the video and PDF are deleted from this computer as soon as processing finishes. The report, transcript and measurements stay only until you close the app. To keep a copy, use Save as PDF or Download JSON on the report page.",
  bans: [
    "No face recognition or identification of people.",
    "No demographic or emotion inference.",
    "No leaderboards or comparisons between speakers.",
  ],
  noClaims: "This produces a descriptive profile, not a grade. There is no overall score.",
};

const KEYS = Object.keys(FALLBACK_COPY) as (keyof ConsentCopy)[];

function isCopy(raw: unknown): raw is ConsentCopy {
  if (typeof raw !== "object" || raw === null) return false;
  const o = raw as Record<string, unknown>;
  return KEYS.every((k) =>
    k === "bans"
      ? Array.isArray(o[k]) && (o[k] as unknown[]).every((s) => typeof s === "string")
      : typeof o[k] === "string",
  );
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** Copy from the API when it serves a complete set, otherwise the fallback. */
export async function loadCopy(fetcher: typeof fetch = fetch): Promise<ConsentCopy> {
  try {
    const res = await fetcher(`${BASE}/api/consent`);
    if (!res.ok) return FALLBACK_COPY;
    const raw: unknown = await res.json();
    return isCopy(raw) ? raw : FALLBACK_COPY;
  } catch {
    return FALLBACK_COPY;
  }
}

/** POST /api/consent body. The backend rejects unknown fields. */
export interface ConsentChoice {
  version: string;
  metrics_only: boolean;
}

export async function postConsent(choice: ConsentChoice, fetcher: typeof fetch = fetch): Promise<void> {
  const res = await fetcher(`${BASE}/api/consent`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(choice),
  });
  if (!res.ok) throw new Error("consent not saved");
}
