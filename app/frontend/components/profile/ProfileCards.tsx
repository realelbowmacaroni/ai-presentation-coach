import { useMemo } from "react";
import type { Legend } from "../../app/report/payload";
import ProfileCard from "./ProfileCard";
import { summarize } from "./summarize";
import type { ProfileEvent, Summary } from "./summarize";
import styles from "./profile.module.css";

export interface ProfileCardsProps {
  events: ProfileEvent[];
  /** Caveat text by caveat key, supplied by the API. Never defined in the UI. */
  caveats?: Record<string, string>;
  durationS?: number;
  /** Limit to these metric ids (e.g. the slides section uses the D metrics). */
  only?: string[];
  /** Exclude these metric ids. */
  omit?: string[];
  /** Group headings, for a section that already has its own h2 (they then render as h3). */
  groupLabels?: { measured: string; experimental: string };
  /** Optional config legend for plain metric names and badge copy (Decision D5). */
  legend?: Legend | null;
}

export default function ProfileCards({ events, caveats = {}, durationS, only, omit, groupLabels, legend }: ProfileCardsProps) {
  const Heading = groupLabels ? "h3" : "h2";
  const sfx = groupLabels ? "-slides" : "";
  const cards = useMemo(
    () =>
      summarize(events, durationS, legend).filter(
        (s) => (!only || only.includes(s.metric)) && !(omit ?? []).includes(s.metric),
      ),
    [events, durationS, legend, only, omit],
  );
  const measured = cards.filter((c) => c.display !== "experimental");
  const experimental = cards.filter((c) => c.display === "experimental");

  const render = (list: Summary[]) =>
    list.map((s) => (
      <ProfileCard key={s.metric} summary={s} caveat={s.caveatKey ? caveats[s.caveatKey] : undefined} legend={legend} />
    ));

  if (cards.length === 0) return <p className="muted">No measurements are available.</p>;

  return (
    <div className={styles.group}>
      {measured.length > 0 && (
        <section aria-labelledby={`profile-measured${sfx}`}>
          <Heading id={`profile-measured${sfx}`}>{groupLabels?.measured ?? "Measured"}</Heading>
          {render(measured)}
        </section>
      )}
      {experimental.length > 0 && (
        <section aria-labelledby={`profile-experimental${sfx}`}>
          <Heading id={`profile-experimental${sfx}`}>{groupLabels?.experimental ?? "Experimental"}</Heading>
          <p className="muted">
            These measurements are less settled than the ones above. Read them as prompts for reflection.
          </p>
          {render(experimental)}
        </section>
      )}
    </div>
  );
}
