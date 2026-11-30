"""Slot C: S5 loudness and audibility from the demuxed mono audio.

Pure Python (no numpy needed). Per window it reports RMS level in dBFS, peak level and the share
of clipped samples; the summary reports the speech-level spread plus extreme flags only
(clipping, low-level stretches). All thresholds come from the ``S5`` block of
``thresholds.yaml``. Events are M2 and carry no target level.

Windows whose RMS sits below ``S5.silence_dbfs`` are treated as pauses and left out of the
speech-level statistics, so pauses are never reported as quiet speech.
"""

from __future__ import annotations

import math
import statistics as st
from collections.abc import Sequence
from typing import Any

from coach.schemas import Event
from coach.slots import AudioClip

S5_CAVEAT = "loudness_audibility"
_FLOOR_DBFS = -120.0


def to_dbfs(amplitude: float) -> float:
    """Convert a linear amplitude (full scale = 1.0) to dBFS, floored at -120."""
    if amplitude <= 0:
        return _FLOOR_DBFS
    return max(_FLOOR_DBFS, 20.0 * math.log10(amplitude))


def window_stats(samples: Sequence[float], clip_level: float) -> tuple[float, float, float]:
    """Return (rms_dbfs, peak_dbfs, clip_ratio) for one window of samples."""
    n = len(samples)
    if n == 0:
        return _FLOOR_DBFS, _FLOOR_DBFS, 0.0
    sq = math.fsum(x * x for x in samples)
    peak = max(max(samples), -min(samples))
    clipped = sum(1 for x in samples if abs(x) >= clip_level)
    return to_dbfs(math.sqrt(sq / n)), to_dbfs(peak), clipped / n


def _event(
    cfg: dict[str, Any], config_hash: str, n: int, t0: float, t1: float, value: dict[str, Any]
) -> Event:
    return Event(
        id=f"S5-{n:04d}",
        metric="S5",
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier="E4",
        measurement_status="M2",
        display="measured",
        caveat_key=S5_CAVEAT,
        pipeline_version=cfg["pipeline_version"],
        config_hash=config_hash,
    )


def _runs(flags: Sequence[bool]) -> list[tuple[int, int]]:
    """Index ranges [a, b) of consecutive True flags."""
    out: list[tuple[int, int]] = []
    start: int | None = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def loudness_events(audio: AudioClip, cfg: dict[str, Any], config_hash: str) -> list[Event]:
    """S5 events: one per window plus a summary event (last). Empty audio gives no events."""
    s5 = cfg["S5"]
    rate = audio.sample_rate
    total = len(audio.samples)
    if rate <= 0 or total == 0:
        return []
    window_s = float(s5["window_s"])
    win = max(1, round(window_s * rate))
    silence_db = float(s5["silence_dbfs"])
    low_db = float(s5["low_level_dbfs"])
    clip_level = float(s5["clip_level"])
    clip_flag_ratio = float(s5["clip_ratio_flag"])
    min_run_s = float(s5["min_low_stretch_s"])

    # (t0, t1, n_samples, rms_dbfs, peak_dbfs, clip_ratio)
    rows: list[tuple[float, float, int, float, float, float]] = []
    for a in range(0, total, win):
        chunk = audio.samples[a : a + win]
        if len(chunk) < win // 2 and rows:
            break  # drop a short tail so it cannot skew the timeline
        rms, peak, clip = window_stats(chunk, clip_level)
        rows.append((a / rate, (a + len(chunk)) / rate, len(chunk), rms, peak, clip))

    events: list[Event] = []
    for t0, t1, _n, rms, peak, clip in rows:
        value = {
            "kind": "window",
            "rms_dbfs": round(rms, 1),
            "peak_dbfs": round(peak, 1),
            "clip_ratio": round(clip, 4),
            "is_pause": rms < silence_db,
            "window_s": window_s,
        }
        events.append(_event(cfg, config_hash, len(events), round(t0, 2), round(t1, 2), value))

    speech = [r for r in rows if r[3] >= silence_db]
    n_total = sum(r[2] for r in rows)
    clipped_samples = sum(r[5] * r[2] for r in rows)
    clip_ratio = clipped_samples / n_total if n_total else 0.0
    clipped_windows = sum(1 for r in rows if r[5] >= clip_flag_ratio)

    stretches: list[dict[str, float]] = []
    if speech:
        low_flags = [silence_db <= r[3] < low_db for r in rows]
        for a, b in _runs(low_flags):
            t0, t1 = rows[a][0], rows[b - 1][1]
            if t1 - t0 >= min_run_s:
                stretches.append({"t_start": round(t0, 2), "t_end": round(t1, 2)})

    flags: list[str] = []
    if clip_ratio >= clip_flag_ratio:
        flags.append("clipping")
    if stretches:
        flags.append("low_level")

    summary: dict[str, Any] = {
        "kind": "summary",
        "speech_windows": len(speech),
        "clip_ratio": round(clip_ratio, 5),
        "clipped_windows": clipped_windows,
        "low_level_stretches": stretches,
        "flags": flags,
        "peak_dbfs": round(max(r[4] for r in rows), 1),
    }
    if speech:
        levels = sorted(r[3] for r in speech)
        summary["median_speech_dbfs"] = round(st.median(levels), 1)
        summary["p10_speech_dbfs"] = round(levels[int(0.10 * (len(levels) - 1))], 1)
        summary["p90_speech_dbfs"] = round(levels[round(0.90 * (len(levels) - 1))], 1)
    events.append(_event(cfg, config_hash, len(events), 0.0, total / rate, summary))
    return events
