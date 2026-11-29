"""Slot C: S4 pitch variation as speaker-normalised semitones.

F0 is extracted with Praat (``parselmouth``, imported lazily so the module loads without it).
Pitch is expressed in semitones relative to the speaker's own median F0, as a timeline plus a
summary, and emitted as M2 events. There are no reference percentiles, and no norms of any
kind are applied. The pitch search range and window lengths come from ``thresholds.yaml``.
"""

from __future__ import annotations

import math
import statistics as st
from collections.abc import Sequence
from typing import Any

from coach.schemas import Event
from coach.slots import AudioClip, PitchTrack

S4_CAVEAT = "pitch_prosody"
MIN_VOICED_FRAMES = 10
_EDGE_TOLERANCE = 0.01


def voiced_only(times: Sequence[float], f0: Sequence[float]) -> tuple[list[float], list[float]]:
    """Drop unvoiced frames (F0 of zero, negative or NaN)."""
    t_out: list[float] = []
    f_out: list[float] = []
    for t, f in zip(times, f0, strict=True):
        if f and f > 0 and not math.isnan(f):
            t_out.append(float(t))
            f_out.append(float(f))
    return t_out, f_out


def hz_to_semitones(f0: Sequence[float], ref_hz: float) -> list[float]:
    return [12.0 * math.log2(f / ref_hz) for f in f0]


def track_from_f0(
    times: Sequence[float],
    f0: Sequence[float],
    floor_hz: float | None = None,
    ceiling_hz: float | None = None,
) -> PitchTrack:
    """Build a ``PitchTrack`` (semitones vs the speaker's own median) from raw F0 frames."""
    t, f = voiced_only(times, f0)
    if len(f) < MIN_VOICED_FRAMES:
        raise ValueError("too few voiced frames for pitch statistics")
    med = st.median(f)
    clipped = 0.0
    if floor_hz is not None and ceiling_hz is not None:
        edge = sum(
            1
            for x in f
            if x <= floor_hz * (1 + _EDGE_TOLERANCE) or x >= ceiling_hz * (1 - _EDGE_TOLERANCE)
        )
        clipped = edge / len(f)
    return PitchTrack(
        times=tuple(t), semitones=tuple(hz_to_semitones(f, med)), clipping_ratio=clipped
    )


class ParselmouthProsody:
    """Slot C adapter (satisfies ``coach.slots.SlotCProsody``)."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.floor_hz = float(cfg["S4"]["pitch_floor_hz"])
        self.ceiling_hz = float(cfg["S4"]["pitch_ceiling_hz"])

    def analyze(self, audio: AudioClip) -> PitchTrack:
        import numpy as np
        import parselmouth

        snd = parselmouth.Sound(
            np.asarray(audio.samples, dtype="float64"), sampling_frequency=audio.sample_rate
        )
        pitch = snd.to_pitch(
            time_step=0.01, pitch_floor=self.floor_hz, pitch_ceiling=self.ceiling_hz
        )
        f0 = pitch.selected_array["frequency"]
        return track_from_f0(pitch.xs(), f0, self.floor_hz, self.ceiling_hz)


def _event(
    cfg: dict[str, Any],
    config_hash: str,
    n: int,
    t0: float,
    t1: float,
    value: dict[str, Any],
) -> Event:
    return Event(
        id=f"S4-{n:04d}",
        metric="S4",
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier="E2",
        measurement_status="M2",
        display="measured",
        caveat_key=S4_CAVEAT,
        pipeline_version=cfg["pipeline_version"],
        config_hash=config_hash,
    )


def pitch_events(
    track: PitchTrack, duration_s: float, cfg: dict[str, Any], config_hash: str
) -> list[Event]:
    """S4 events: a timeline of windowed spread (semitones) plus a summary event (last)."""
    s = list(track.semitones)
    t = list(track.times)
    if len(s) < MIN_VOICED_FRAMES:
        return []
    window_s = float(cfg["S1"]["window_s"])
    hop_s = float(cfg["S1"]["hop_s"])
    if duration_s <= window_s:
        starts = [0.0]
        window_s = max(duration_s, 1e-6)
    else:
        starts = []
        x = 0.0
        while x + window_s <= duration_s + 1e-9:
            starts.append(x)
            x += hop_s
    ordered = sorted(s)
    p10 = ordered[int(0.10 * (len(ordered) - 1))]
    p90 = ordered[round(0.90 * (len(ordered) - 1))]
    events: list[Event] = []
    for w0 in starts:
        w1 = w0 + window_s
        vals = [v for tt, v in zip(t, s, strict=True) if w0 <= tt < w1]
        if len(vals) >= MIN_VOICED_FRAMES:
            value = {
                "kind": "window",
                "sd_semitones": round(st.pstdev(vals), 2),
                "voiced_frames": len(vals),
                "window_s": cfg["S1"]["window_s"],
            }
            events.append(_event(cfg, config_hash, len(events), round(w0, 2), round(w1, 2), value))
    summary = {
        "kind": "summary",
        "sd_semitones": round(st.pstdev(s), 2),
        "range_p10_p90_semitones": round(p90 - p10, 2),
        "voiced_frames": len(s),
        "clipping_ratio": round(track.clipping_ratio, 3),
        "reference": "speaker_median",
    }
    events.append(_event(cfg, config_hash, len(events), 0.0, duration_s, summary))
    return events
