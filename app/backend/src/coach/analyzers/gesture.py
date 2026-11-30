"""Slot D pose and hands landmarks -> B1 gesture energy.

Landmarks only: wrist positions from a local pose model, refined by a local hand
model when a hand is found next to the pose wrist. Nothing else is read from the
image and no frames are kept after extraction. Energy is wrist travel per second,
in shoulder widths (both wrists summed), smoothed with a frame-rate-aware
filter and averaged into fixed bins. Only frames that passed the framing gate
are used; a skipped gate yields no events.

The pure functions need no heavy dependencies. MediaPipe and OpenCV are imported
lazily inside ``MediaPipeLandmarker`` and are optional extras.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coach.analyzers.framing_gate import (
    FrameLandmarks,
    GateDecision,
    GateParams,
    Landmark,
    evaluate,
)
from coach.schemas import Event
from coach.slots import FrameRef, LandmarkTrack, PoseSample

METRIC = "B1"
EVIDENCE_TIER = "E2"
CAVEAT_KEY = "gesture_descriptive"
MODELS_DIR_ENV = "COACH_MODELS_DIR"
POSE_MODEL = "pose_landmarker_lite.task"
HANDS_MODEL = "hand_landmarker.task"

# Documented defaults used only when a key is absent from the B1 config section.
FALLBACKS: dict[str, float] = {
    "sample_fps": 5.0,
    "bin_s": 5.0,
    "smooth_tau_s": 0.5,  # time constant of the exponential smoothing
    "max_gap_factor": 2.5,  # intervals longer than this many sample periods are dropped
    "hand_match_shoulder_widths": 1.0,
}


@dataclass(frozen=True)
class B1Params:
    sample_fps: float
    bin_s: float
    smooth_tau_s: float
    max_gap_factor: float

    @classmethod
    def from_config(cls, cfg: dict[str, Any] | None) -> B1Params:
        section = (cfg or {}).get("B1") or {}

        def get(key: str) -> float:
            value = section.get(key)
            return FALLBACKS[key] if value is None else float(value)

        return cls(
            sample_fps=get("sample_fps"),
            bin_s=get("bin_s"),
            smooth_tau_s=get("smooth_tau_s"),
            max_gap_factor=get("max_gap_factor"),
        )


# ------------------------------------------------------------------ pure maths


def raw_energy(track: LandmarkTrack, params: B1Params) -> list[tuple[float, float]]:
    """(t, shoulder widths per second) for each pair of consecutive usable samples."""
    out: list[tuple[float, float]] = []
    max_dt = params.max_gap_factor / params.sample_fps
    prev: PoseSample | None = None
    for s in track.samples:
        if s.left_wrist is None or s.right_wrist is None or not s.shoulder_width:
            prev = None
            continue
        if prev is not None:
            dt = s.t - prev.t
            if 0 < dt <= max_dt and prev.left_wrist and prev.right_wrist and prev.shoulder_width:
                sw = (s.shoulder_width + prev.shoulder_width) / 2
                d = math.dist(s.left_wrist, prev.left_wrist) + math.dist(
                    s.right_wrist, prev.right_wrist
                )
                out.append((s.t, d / sw / dt))
        prev = s
    return out


def smooth(series: Sequence[tuple[float, float]], tau_s: float) -> list[tuple[float, float]]:
    """Exponential smoothing whose weight depends on elapsed time, not sample count."""
    if tau_s <= 0:
        return list(series)
    out: list[tuple[float, float]] = []
    state: float | None = None
    last_t = 0.0
    for t, v in series:
        if state is None:
            state = v
        else:
            alpha = 1.0 - math.exp(-(t - last_t) / tau_s)
            state += alpha * (v - state)
        last_t = t
        out.append((t, state))
    return out


def bin_energy(series: Sequence[tuple[float, float]], bin_s: float) -> list[dict[str, float]]:
    """Mean energy per time bin; empty bins are omitted rather than reported as zero."""
    acc: dict[int, list[float]] = {}
    for t, v in series:
        acc.setdefault(int(t // bin_s), []).append(v)
    return [
        {"t_start": i * bin_s, "t_end": (i + 1) * bin_s, "energy": sum(v) / len(v), "n": len(v)}
        for i, v in sorted(acc.items())
    ]


def energy_bins(track: LandmarkTrack, params: B1Params) -> list[dict[str, float]]:
    if not track.framing_ok:
        return []
    return bin_energy(smooth(raw_energy(track, params), params.smooth_tau_s), params.bin_s)


def build_events(
    track: LandmarkTrack,
    params: B1Params,
    pipeline_version: str,
    config_hash: str,
) -> list[Event]:
    """Section 4.3 B1 events at M2. A gated-out track yields an empty list."""
    return [
        Event(
            id=f"{METRIC}-{i:04d}",
            metric=METRIC,
            t_start=b["t_start"],
            t_end=b["t_end"],
            value={
                "energy": round(b["energy"], 4),
                "unit": "shoulder_widths_per_second",
                "samples": int(b["n"]),
            },
            evidence_tier=EVIDENCE_TIER,
            measurement_status="M2",
            display="experimental",
            caveat_key=CAVEAT_KEY,
            pipeline_version=pipeline_version,
            config_hash=config_hash,
        )
        for i, b in enumerate(energy_bins(track, params))
    ]


def to_track(
    frames: Sequence[FrameLandmarks], decision: GateDecision, aspect: float = 1.0
) -> LandmarkTrack:
    """Keep only gate-passing frames. x is scaled by the image aspect (width / height) so
    that distances are isotropic; the unit is image heights."""
    if not decision.framing_ok:
        return LandmarkTrack(samples=(), framing_ok=False, skip_reason=decision.reason)
    keep = set(decision.passing_times)
    samples: list[PoseSample] = []
    for f in frames:
        pts = (f.left_shoulder, f.right_shoulder, f.left_wrist, f.right_wrist)
        if f.t not in keep or any(p is None for p in pts):
            continue
        ls, rs, lw, rw = pts
        assert ls and rs and lw and rw
        samples.append(
            PoseSample(
                t=f.t,
                person_detected=True,
                left_wrist=(lw.x * aspect, lw.y),
                right_wrist=(rw.x * aspect, rw.y),
                shoulder_width=math.hypot((ls.x - rs.x) * aspect, ls.y - rs.y),
            )
        )
    return LandmarkTrack(samples=tuple(samples), framing_ok=True)


def analyze_frames(
    frames: Sequence[FrameLandmarks],
    cfg: dict[str, Any],
    config_hash: str,
    aspect: float = 1.0,
) -> tuple[GateDecision, LandmarkTrack, list[Event]]:
    """Gate, then compute B1 events. Skipped gate: no events, exclusion on the decision."""
    decision = evaluate(frames, GateParams.from_config(cfg))
    track = to_track(frames, decision, aspect)
    events = decision.filter_events(
        build_events(track, B1Params.from_config(cfg), str(cfg.get("pipeline_version", "")), config_hash)
    )
    return decision, track, events


# ------------------------------------------------------------- MediaPipe (lazy)


def resolve_models_dir(models_dir: str | os.PathLike[str] | None = None) -> Path:
    """Explicit argument, then ``COACH_MODELS_DIR``, then the installer's per-user folder."""
    chosen = models_dir or os.environ.get(MODELS_DIR_ENV)
    if chosen:
        return Path(chosen)
    # Imported here: coach.models.download imports MODELS_DIR_ENV from this module.
    from coach.models.download import default_models_dir

    return default_models_dir()


def _lm(p: Any, visibility: float | None = None) -> Landmark:
    vis = getattr(p, "visibility", None) if visibility is None else visibility
    return Landmark(float(p.x), float(p.y), 1.0 if vis is None else float(vis))


class MediaPipeLandmarker:
    """Pose plus hands landmarker. Needs the optional ``vision`` extra and model files."""

    def __init__(
        self,
        models_dir: str | os.PathLike[str] | None = None,
        cfg: dict[str, Any] | None = None,
        use_hands: bool = True,
    ) -> None:
        self.models_dir = resolve_models_dir(models_dir)
        self.cfg = cfg or {}
        self.use_hands = use_hands
        for name in (POSE_MODEL, *( [HANDS_MODEL] if use_hands else [])):
            if not (self.models_dir / name).is_file():
                raise FileNotFoundError(f"landmark model file missing: {name}")

    def _options(self):
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision

        running = vision.RunningMode.VIDEO
        pose = vision.PoseLandmarkerOptions(
            base_options=mpp.BaseOptions(model_asset_path=str(self.models_dir / POSE_MODEL)),
            running_mode=running,
            num_poses=1,
        )
        hands = vision.HandLandmarkerOptions(
            base_options=mpp.BaseOptions(model_asset_path=str(self.models_dir / HANDS_MODEL)),
            running_mode=running,
            num_hands=2,
        )
        return vision, pose, hands

    def extract_video(self, video_path: str, sample_fps: float | None = None):
        """Return (list[FrameLandmarks], aspect). Frames are discarded after each step."""
        import cv2

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError("cannot open video for landmark extraction")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0

        def frames():
            idx = 0
            step = max(1, round(fps / (sample_fps or B1Params.from_config(self.cfg).sample_fps)))
            while cap.grab():
                if idx % step == 0:
                    ok, bgr = cap.retrieve()
                    if not ok:
                        break
                    yield idx / fps, cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                idx += 1

        try:
            return self._run(frames())
        finally:
            cap.release()

    def _run(self, images):
        import mediapipe as mp

        vision, pose_opts, hand_opts = self._options()
        out: list[FrameLandmarks] = []
        aspect = 1.0
        match = FALLBACKS["hand_match_shoulder_widths"]
        pose = vision.PoseLandmarker.create_from_options(pose_opts)
        hands = vision.HandLandmarker.create_from_options(hand_opts) if self.use_hands else None
        try:
            for t, rgb in images:
                h, w = rgb.shape[:2]
                aspect = w / h
                img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                ms = int(t * 1000)
                res = pose.detect_for_video(img, ms)
                if not res.pose_landmarks:
                    out.append(FrameLandmarks(t, person_detected=False))
                    continue
                pl = res.pose_landmarks[0]
                ls, rs, lw, rw = _lm(pl[11]), _lm(pl[12]), _lm(pl[15]), _lm(pl[16])
                if hands is not None:
                    hr = hands.detect_for_video(img, ms)
                    sw = math.hypot((ls.x - rs.x) * aspect, ls.y - rs.y) or 1e-6
                    found = [
                        (hl[0], hd[0].score if hd else 1.0)
                        for hl, hd in zip(hr.hand_landmarks, hr.handedness, strict=False)
                    ]
                    lw = self._refine(lw, found, aspect, sw * match)
                    rw = self._refine(rw, found, aspect, sw * match)
                out.append(FrameLandmarks(t, True, ls, rs, lw, rw))
        finally:
            pose.close()
            if hands is not None:
                hands.close()
        return out, aspect

    @staticmethod
    def _refine(wrist: Landmark, found, aspect: float, radius: float) -> Landmark:
        best = None
        for hand_wrist, score in found:
            d = math.hypot((hand_wrist.x - wrist.x) * aspect, hand_wrist.y - wrist.y)
            if d <= radius and (best is None or d < best[0]):
                best = (d, hand_wrist, score)
        if best is None:
            return wrist
        return Landmark(float(best[1].x), float(best[1].y), max(wrist.visibility, float(best[2])))

    def track_video(self, video_path: str, config_hash: str = ""):
        """Gate and B1 for a video: (decision, track, events)."""
        frames, aspect = self.extract_video(video_path)
        return analyze_frames(frames, self.cfg, config_hash, aspect)

    def track(
        self,
        frames: tuple[FrameRef, ...],
        load_image: Callable[[FrameRef], Any] | None = None,
    ) -> LandmarkTrack:
        """Slot D entry point. ``load_image`` maps a FrameRef to an RGB array."""
        if load_image is None:
            raise ValueError("a frame loader is required to read pixels for Slot D")
        images = ((f.t, load_image(f)) for f in frames)
        fl, aspect = self._run(images)
        decision = evaluate(fl, GateParams.from_config(self.cfg))
        return to_track(fl, decision, aspect)
