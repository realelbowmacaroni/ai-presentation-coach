"""Slot D auto framing gate: decide whether B1 (gesture energy) may run.

Deterministic and landmark-only. Pose models extrapolate wrists that are outside
the frame, so a wrist counts only when it lies inside the frame with enough
landmark visibility. If the wrists are not usable on enough sampled frames, or
the upper body is not present, B1 is skipped and an exclusion record with a
reason code is returned so the manifest can list it. No fake zeros are emitted.

Edited footage (cuts to audience or close-up shots, slide-only stretches) is
judged on the stretches where the speaker's upper body is in frame: the wrist
share is taken over those frames, not over the whole clip. Two guards keep
that from letting the wrong footage through: the upper body must be in frame
on a minimum share of all sampled frames (a zero-body or corner-webcam clip
has almost none), and a minimum number of frames with both wrists usable must
exist (a few lucky frames never switch B1 on).

Thresholds come from ``framing_gate`` in the config; the fallbacks below are
documented defaults used only when a key is absent.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from coach.slots import LandmarkTrack, PoseSample

# Documented defaults for keys that are missing from the config (see PR notes).
FALLBACKS: dict[str, float] = {
    "min_wrist_visibility": 0.6,  # share of upper-body frames with both wrists usable
    "min_person_detected": 0.5,  # share of all sampled frames with the upper body present
    "min_usable_frames": 50,  # frames with both wrists usable (10 s at 5 fps)
    "min_sample_frames": 25,
    "wrist_landmark_visibility": 0.5,  # per-landmark visibility floor
    "upper_body_landmark_visibility": 0.5,
    "frame_edge_margin": 0.0,  # normalised margin a wrist must keep from the border
}

# Reason codes. The manifest maps them to user-facing copy.
REASON_TOO_FEW_FRAMES = "too_few_sampled_frames"
REASON_NO_UPPER_BODY = "upper_body_not_present"
REASON_WRISTS_NOT_VISIBLE = "wrists_not_in_frame_or_low_visibility"

EXCLUDED_METRIC = "B1"


@dataclass(frozen=True)
class Landmark:
    """Normalised image coordinates (0..1) with the model's visibility score."""

    x: float
    y: float
    visibility: float = 1.0


@dataclass(frozen=True)
class FrameLandmarks:
    """Pose landmarks for one sampled frame (all optional)."""

    t: float
    person_detected: bool = True
    left_shoulder: Landmark | None = None
    right_shoulder: Landmark | None = None
    left_wrist: Landmark | None = None
    right_wrist: Landmark | None = None


@dataclass(frozen=True)
class GateParams:
    min_wrist_share: float
    min_upper_body_share: float
    min_sample_frames: int
    min_usable_frames: int
    wrist_visibility: float
    upper_body_visibility: float
    edge_margin: float

    @classmethod
    def from_config(cls, cfg: dict[str, Any] | None) -> GateParams:
        section = (cfg or {}).get("framing_gate") or {}

        def get(key: str) -> float:
            value = section.get(key)
            return FALLBACKS[key] if value is None else value

        return cls(
            min_wrist_share=float(get("min_wrist_visibility")),
            min_upper_body_share=float(get("min_person_detected")),
            min_sample_frames=int(get("min_sample_frames")),
            min_usable_frames=int(get("min_usable_frames")),
            wrist_visibility=float(get("wrist_landmark_visibility")),
            upper_body_visibility=float(get("upper_body_landmark_visibility")),
            edge_margin=float(get("frame_edge_margin")),
        )


@dataclass(frozen=True)
class GateDecision:
    framing_ok: bool
    reason: str | None
    frames_sampled: int
    frames_upper_body: int
    frames_wrists_ok: int
    upper_body_share: float
    wrist_share: float
    passing_times: tuple[float, ...] = field(default=())

    @property
    def exclusion(self) -> dict[str, str] | None:
        """Manifest record for a skipped B1, or None when B1 may run."""
        if self.framing_ok:
            return None
        return {"metric": EXCLUDED_METRIC, "reason": self.reason or REASON_WRISTS_NOT_VISIBLE}

    def filter_events(self, events: Iterable[Any]) -> list[Any]:
        """Return B1 events only when the gate passed; a skip never yields events."""
        return list(events) if self.framing_ok else []

    def stats(self) -> dict[str, float | int]:
        return {
            "frames_sampled": self.frames_sampled,
            "frames_upper_body": self.frames_upper_body,
            "frames_wrists_ok": self.frames_wrists_ok,
            "upper_body_share": round(self.upper_body_share, 3),
            "wrist_share": round(self.wrist_share, 3),
        }


def _inside(p: Landmark | None, min_vis: float, margin: float) -> bool:
    if p is None or p.visibility < min_vis:
        return False
    return margin <= p.x <= 1.0 - margin and margin <= p.y <= 1.0 - margin


def upper_body_present(f: FrameLandmarks, params: GateParams) -> bool:
    if not f.person_detected:
        return False
    return all(
        _inside(s, params.upper_body_visibility, 0.0) for s in (f.left_shoulder, f.right_shoulder)
    )


def wrists_usable(f: FrameLandmarks, params: GateParams) -> bool:
    return all(
        _inside(w, params.wrist_visibility, params.edge_margin)
        for w in (f.left_wrist, f.right_wrist)
    )


def evaluate(frames: Sequence[FrameLandmarks], params: GateParams | None = None) -> GateDecision:
    """Decide whether B1 may run, from sampled-frame landmarks."""
    p = params or GateParams.from_config(None)
    n = len(frames)
    body = [f for f in frames if upper_body_present(f, p)]
    good = [f for f in body if wrists_usable(f, p)]
    body_share = len(body) / n if n else 0.0
    # Wrists are judged on the frames where the upper body is in frame.
    wrist_share = len(good) / len(body) if body else 0.0

    reason: str | None = None
    if n < p.min_sample_frames:
        reason = REASON_TOO_FEW_FRAMES
    elif body_share < p.min_upper_body_share:
        reason = REASON_NO_UPPER_BODY
    elif wrist_share < p.min_wrist_share or len(good) < p.min_usable_frames:
        reason = REASON_WRISTS_NOT_VISIBLE

    return GateDecision(
        framing_ok=reason is None,
        reason=reason,
        frames_sampled=n,
        frames_upper_body=len(body),
        frames_wrists_ok=len(good),
        upper_body_share=body_share,
        wrist_share=wrist_share,
        passing_times=tuple(f.t for f in good) if reason is None else (),
    )


def to_landmark_track(frames: Sequence[FrameLandmarks], decision: GateDecision) -> LandmarkTrack:
    """Build the Slot D LandmarkTrack. A skipped gate carries no samples."""
    if not decision.framing_ok:
        return LandmarkTrack(samples=(), framing_ok=False, skip_reason=decision.reason)
    keep = set(decision.passing_times)
    samples: list[PoseSample] = []
    for f in frames:
        if f.t not in keep or f.left_shoulder is None or f.right_shoulder is None:
            continue
        if f.left_wrist is None or f.right_wrist is None:
            continue
        dx = f.left_shoulder.x - f.right_shoulder.x
        dy = f.left_shoulder.y - f.right_shoulder.y
        samples.append(
            PoseSample(
                t=f.t,
                person_detected=True,
                left_wrist=(f.left_wrist.x, f.left_wrist.y),
                right_wrist=(f.right_wrist.x, f.right_wrist.y),
                shoulder_width=(dx * dx + dy * dy) ** 0.5,
            )
        )
    return LandmarkTrack(samples=tuple(samples), framing_ok=True, skip_reason=None)
