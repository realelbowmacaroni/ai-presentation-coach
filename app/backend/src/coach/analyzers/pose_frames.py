"""Slot D glue: feed Slot 0 frames to the MediaPipe landmarker and the framing gate.

Slot 0 writes every video frame to disk. This adapter picks frames at the
configured sampling rate, loads them as RGB arrays and calls the landmarker,
which applies the framing gate (skip means no samples, never zeros).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from coach.analyzers.gesture import B1Params, MediaPipeLandmarker
from coach.slots import FrameRef, LandmarkTrack


def subsample(frames: tuple[FrameRef, ...], sample_fps: float) -> tuple[FrameRef, ...]:
    """Keep roughly ``sample_fps`` frames per second, in time order."""
    if sample_fps <= 0:
        return frames
    step = 1.0 / sample_fps
    out: list[FrameRef] = []
    next_t = float("-inf")
    for f in frames:
        if f.t >= next_t:
            out.append(f)
            next_t = f.t + step - 1e-9
    return tuple(out)


def load_rgb(path: Path) -> Any:
    import cv2  # lazy: optional ``vision`` extra

    bgr = cv2.imread(str(path))
    if bgr is None:
        raise RuntimeError("cannot read extracted frame")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


class FramePose:
    """Slot D adapter (``coach.slots.SlotDPose``)."""

    def __init__(
        self,
        landmarker: MediaPipeLandmarker,
        frame_path: Callable[[FrameRef], Path],
        cfg: dict[str, Any],
    ) -> None:
        self.landmarker = landmarker
        self.frame_path = frame_path
        self.sample_fps = B1Params.from_config(cfg).sample_fps

    def track(self, frames: tuple[FrameRef, ...]) -> LandmarkTrack:
        picked = subsample(frames, self.sample_fps)
        return self.landmarker.track(picked, load_image=lambda f: load_rgb(self.frame_path(f)))
