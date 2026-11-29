import { useMemo } from "react";
import ProfileCard from "./ProfileCard";
import { summarize } from "./summarize";
import type { ProfileEvent, Summary } from "./summarize";
import styles from "./profile.module.css";

export interface ProfileCardsProps {
  events: ProfileEvent[];
  /** Caveat text by caveat key, supplied by the API. Never defined in the UI. */
  caveats?: Record<string, string>;
  durationS?: number;
  /** Limit to these metric ids (e.g. the Track A deck card uses D1 and D2). */
  only?: string[];
  /** Exclude these metric ids. */
  omit?: string[];
}

export default function ProfileCards({ events, caveats = {}, durationS, only, omit }: ProfileCardsProps) {
  const cards = useMemo(
    () =>
      summarize(events, durationS).filter(
        (s) => (!only || only.includes(s.metric)) && !(omit ?? []).includes(s.metric),
      ),
    [events, durationS, only, omit],
  );
  const measured = cards.filter((c) => c.display !== "experimental");
  const experimental = cards.filter((c) => c.display === "experimental");

  const render = (list: Summary[]) =>
    list.map((s) => (
      <ProfileCard key={s.metric} summary={s} caveat={s.caveatKey ? caveats[s.caveatKey] : undefined} />
    ));

  if (cards.length === 0) return <p className="muted">No measurements are available.</p>;

  return (
    <div className={styles.group}>
      {measured.length > 0 && (
        <section aria-labelledby="profile-measured">
          <h2 id="profile-measured">Measured</h2>
          {render(measured)}
        </section>
      )}
      {experimental.length > 0 && (
        <section aria-labelledby="profile-experimental">
          <h2 id="profile-experimental">Experimental</h2>
          <p className="muted">
            These measurements are less settled than the ones above. Read them as prompts for reflection.
          </p>
          {render(experimental)}
        </section>
      )}
    </div>
  );
}
