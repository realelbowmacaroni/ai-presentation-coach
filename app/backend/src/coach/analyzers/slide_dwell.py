"""Slot E: D3 time per slide, descriptive and relative to the speaker's own median.

From slide-change times (typed or auto-synced) it computes how long each slide stayed up and
each slide's ratio to the speaker's median dwell. There are no fixed bands and no targets:
no study links uniform seconds-per-slide to talk quality. Events are E4 and M2.
"""

from __future__ import annotations

import statistics as st
from collections.abc import Sequence
from typing import Any

from coach.schemas import Event

D3_CAVEAT = "slide_dwell"
# Change times closer together than this are one change (duplicate entries, double clicks).
_DUPLICATE_TOLERANCE_S = 0.05


def clean_times(slide_times: Sequence[float], duration_s: float) -> list[float]:
    """Sort, drop negatives, times past the end of the talk, and duplicate changes."""
    out: list[float] = []
    for t in sorted(float(x) for x in slide_times):
        if t < 0 or t >= duration_s:
            continue
        if out and t - out[-1] < _DUPLICATE_TOLERANCE_S:
            continue
        out.append(t)
    return out


def _event(
    cfg: dict[str, Any], config_hash: str, n: int, t0: float, t1: float, value: dict[str, Any]
) -> Event:
    return Event(
        id=f"D3-{n:04d}",
        metric="D3",
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier="E4",
        measurement_status="M2",
        display="measured",
        caveat_key=D3_CAVEAT,
        pipeline_version=cfg["pipeline_version"],
        config_hash=config_hash,
    )


def dwell_events(
    slide_times: Sequence[float], duration_s: float, cfg: dict[str, Any], config_hash: str
) -> list[Event]:
    """D3 events: one per slide plus a summary (last). The last slide runs to the end of the talk.

    ``slide_times`` are slide start times in seconds on the talk timeline; order and duplicates
    do not matter. Slide numbers (1-based) follow the cleaned time order.
    """
    times = clean_times(slide_times, duration_s)
    if not times or duration_s <= 0:
        return []
    ends = times[1:] + [float(duration_s)]
    dwells = [e - s for s, e in zip(times, ends, strict=True)]
    median = st.median(dwells)
    events: list[Event] = []
    for i, (s, e, d) in enumerate(zip(times, ends, dwells, strict=True)):
        value = {
            "kind": "window",
            "slide": i + 1,
            "dwell_s": round(d, 2),
            "ratio_to_median": round(d / median, 2) if median > 0 else None,
        }
        events.append(_event(cfg, config_hash, len(events), round(s, 2), round(e, 2), value))
    longest = max(range(len(dwells)), key=dwells.__getitem__)
    shortest = min(range(len(dwells)), key=dwells.__getitem__)
    summary = {
        "kind": "summary",
        "n_slides": len(times),
        "median_dwell_s": round(median, 2),
        "longest_slide": longest + 1,
        "shortest_slide": shortest + 1,
        "reference": "speaker_median",
    }
    events.append(_event(cfg, config_hash, len(events), 0.0, float(duration_s), summary))
    return events
