"""S1 pace and S2 pauses from word timestamps (pure functions, no I/O).

Ported from the prototype's speech metrics. Thresholds (window and hop lengths, extreme-pace
flags, minimum pause length, pause buckets) come from the parsed ``thresholds.yaml`` mapping
passed in by the caller; nothing is hardcoded here. Pace is expressed relative to the speaker's
own median. No target values and no good/bad labels are produced.
"""

from __future__ import annotations

import statistics as st
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

from coach.schemas import Event
from coach.slots import Word

S1_CAVEAT = "wpm_no_target"
S2_CAVEAT = "pause_descriptive"


def wpm_windows(
    words: Sequence[Word], duration_s: float, window_s: float, hop_s: float
) -> list[dict[str, float]]:
    """Rolling words-per-minute. A word belongs to a window if its midpoint is inside it.

    A talk shorter than one window gets a single window spanning the whole talk.
    """
    if duration_s <= 0:
        return []
    if duration_s <= window_s:
        starts = [0.0]
        window_s = duration_s
    else:
        starts = []
        s = 0.0
        while s + window_s <= duration_s + 1e-9:
            starts.append(s)
            s += hop_s
    out = []
    for s in starts:
        e = s + window_s
        n = sum(1 for w in words if s <= (w.t0 + w.t1) / 2 < e)
        out.append(
            {
                "t_start": round(s, 2),
                "t_end": round(e, 2),
                "wpm": round(n * 60.0 / window_s, 1),
                "words": n,
            }
        )
    return out


def find_pauses(words: Sequence[Word], min_pause_s: float) -> list[dict[str, float]]:
    """Gaps between consecutive words that are at least ``min_pause_s`` long."""
    out = []
    for a, b in pairwise(words):
        gap = b.t0 - a.t1
        if gap >= min_pause_s:
            out.append({"t_start": round(a.t1, 3), "t_end": round(b.t0, 3), "dur": round(gap, 3)})
    return out


def pause_buckets(pauses: Sequence[dict[str, float]], edges: Sequence[float]) -> dict[str, int]:
    """Counts by length bucket; edges ascending, the last bucket is open-ended."""
    labels = [
        f"{e:g}-{edges[i + 1]:g}s" if i + 1 < len(edges) else f">={e:g}s"
        for i, e in enumerate(edges)
    ]
    counts = dict.fromkeys(labels, 0)
    for p in pauses:
        idx = None
        for i, e in enumerate(edges):
            if p["dur"] >= e:
                idx = i
        if idx is not None:
            counts[labels[idx]] += 1
    return counts


def _event(
    cfg: dict[str, Any],
    config_hash: str,
    metric: str,
    n: int,
    t0: float,
    t1: float,
    value: dict[str, Any],
    caveat_key: str,
) -> Event:
    return Event(
        id=f"{metric}-{n:04d}",
        metric=metric,
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier="E4",
        measurement_status="M2",
        display="measured",
        caveat_key=caveat_key,
        pipeline_version=cfg["pipeline_version"],
        config_hash=config_hash,
    )


def pace_events(
    words: Sequence[Word], duration_s: float, cfg: dict[str, Any], config_hash: str
) -> list[Event]:
    """S1 events: one per rolling window plus one whole-talk summary (last)."""
    c = cfg["S1"]
    windows = wpm_windows(words, duration_s, c["window_s"], c["hop_s"])
    if not windows:
        return []
    speeds = [w["wpm"] for w in windows]
    median = st.median(speeds)
    events: list[Event] = []
    for i, w in enumerate(windows):
        flags = []
        if w["wpm"] < c["extreme_low_wpm"]:
            flags.append("window_below_extreme_low")
        if w["wpm"] > c["extreme_high_wpm"]:
            flags.append("window_above_extreme_high")
        value = {
            "kind": "window",
            "wpm": w["wpm"],
            "words": int(w["words"]),
            "window_s": c["window_s"],
            "relative_to_median": round(w["wpm"] / median, 3) if median else None,
            "flags": flags,
        }
        events.append(_event(cfg, config_hash, "S1", i, w["t_start"], w["t_end"], value, S1_CAVEAT))
    mean = st.fmean(speeds)
    sd = st.pstdev(speeds) if len(speeds) > 1 else 0.0
    lo = min(windows, key=lambda w: w["wpm"])
    hi = max(windows, key=lambda w: w["wpm"])
    total_words = len(words)
    summary = {
        "kind": "summary",
        "overall_wpm": round(total_words * 60.0 / duration_s, 1),
        "median_wpm": round(median, 1),
        "mean_wpm": round(mean, 1),
        "sd_wpm": round(sd, 1),
        "cv": round(sd / mean, 3) if mean else None,
        "min_window": {"t_start": lo["t_start"], "t_end": lo["t_end"], "wpm": lo["wpm"]},
        "max_window": {"t_start": hi["t_start"], "t_end": hi["t_end"], "wpm": hi["wpm"]},
        "n_windows": len(windows),
    }
    events.append(_event(cfg, config_hash, "S1", len(windows), 0.0, duration_s, summary, S1_CAVEAT))
    return events


def pause_events(
    words: Sequence[Word], duration_s: float, cfg: dict[str, Any], config_hash: str
) -> list[Event]:
    """S2 events: one per pause at or above the configured minimum, plus a summary (last)."""
    c = cfg["S2"]
    found = find_pauses(words, c["min_pause_s"])
    events = [
        _event(
            cfg,
            config_hash,
            "S2",
            i,
            p["t_start"],
            p["t_end"],
            {"kind": "pause", "pause_s": p["dur"]},
            S2_CAVEAT,
        )
        for i, p in enumerate(found)
    ]
    total = sum(p["dur"] for p in found)
    summary = {
        "kind": "summary",
        "count": len(found),
        "total_pause_s": round(total, 2),
        "longest_s": max((p["dur"] for p in found), default=0.0),
        "pauses_per_min": round(len(found) / (duration_s / 60), 1) if duration_s > 0 else None,
        "buckets": pause_buckets(found, c["buckets_s"]),
        "min_pause_s": c["min_pause_s"],
    }
    events.append(_event(cfg, config_hash, "S2", len(found), 0.0, duration_s, summary, S2_CAVEAT))
    return events
