"""B3 facing-the-camera proxy from head orientation (Slot D, Face Landmarker).

Head yaw and pitch only. This is not eye-gaze tracking, and nothing about who the
person is or how they feel is read from the image. A frame counts as facing when
both angles are inside the configured tolerances. Frames with no detected face are
reported as "no face" and are never counted as looking away.

Angles come from the landmarker's facial transformation matrix when it is
available, otherwise from landmark geometry. Both are pure functions. MediaPipe and
OpenCV are imported lazily inside ``MediaPipeFaceLandmarker`` (optional extras).
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coach.analyzers.gesture import resolve_models_dir
from coach.schemas import Event
from coach.slots import FrameRef

METRIC = "B3"
EVIDENCE_TIER = "E2"
CAVEAT_KEY = "facing_descriptive"
FACE_MODEL = "face_landmarker.task"

# Documented defaults used only when a key is absent from the B3 config section.
FALLBACKS: dict[str, float] = {
    "sample_fps": 5.0,
    "bin_s": 5.0,
    "yaw_tolerance_deg": 25.0,
    "pitch_tolerance_deg": 20.0,
    # Landmark fallback only: nose-tip position between eye line and chin when facing forward.
    "neutral_pitch_ratio": 0.45,
    # Head-crop retry (small faces, e.g. a webcam inset). Used only after a full-frame miss.
    "head_crop_enabled": 1.0,
    "head_crop_margin": 2.4,
    "head_crop_min_px": 48.0,
    "head_crop_target_px": 256.0,
    "head_min_visibility": 0.5,
}


@dataclass(frozen=True)
class B3Params:
    sample_fps: float
    bin_s: float
    yaw_tolerance_deg: float
    pitch_tolerance_deg: float
    neutral_pitch_ratio: float
    head_crop_enabled: float = FALLBACKS["head_crop_enabled"]
    head_crop_margin: float = FALLBACKS["head_crop_margin"]
    head_crop_min_px: float = FALLBACKS["head_crop_min_px"]
    head_crop_target_px: float = FALLBACKS["head_crop_target_px"]
    head_min_visibility: float = FALLBACKS["head_min_visibility"]

    @classmethod
    def from_config(cls, cfg: dict[str, Any] | None) -> B3Params:
        section = (cfg or {}).get("B3") or {}

        def get(key: str) -> float:
            value = section.get(key)
            return FALLBACKS[key] if value is None else float(value)

        return cls(
            sample_fps=get("sample_fps"),
            bin_s=get("bin_s"),
            yaw_tolerance_deg=get("yaw_tolerance_deg"),
            pitch_tolerance_deg=get("pitch_tolerance_deg"),
            neutral_pitch_ratio=get("neutral_pitch_ratio"),
            head_crop_enabled=get("head_crop_enabled"),
            head_crop_margin=get("head_crop_margin"),
            head_crop_min_px=get("head_crop_min_px"),
            head_crop_target_px=get("head_crop_target_px"),
            head_min_visibility=get("head_min_visibility"),
        )


@dataclass(frozen=True)
class HeadSample:
    """One sampled frame. ``yaw_deg``/``pitch_deg`` are None when no face was found."""

    t: float
    yaw_deg: float | None = None
    pitch_deg: float | None = None

    @property
    def face_found(self) -> bool:
        return self.yaw_deg is not None and self.pitch_deg is not None


# ------------------------------------------------------------------ pure maths


def angles_from_matrix(matrix: Sequence[Sequence[float]]) -> tuple[float, float]:
    """(yaw, pitch) in degrees from a 3x3 or 4x4 facial transformation matrix.

    The face looks along its local +z axis; in the camera frame a face turned straight
    at the camera has that axis at (0, 0, 1). Any uniform scale is removed first.
    """
    fx, fy, fz = matrix[0][2], matrix[1][2], matrix[2][2]
    norm = math.sqrt(fx * fx + fy * fy + fz * fz)
    if norm == 0:
        raise ValueError("degenerate rotation matrix")
    fx, fy, fz = fx / norm, fy / norm, fz / norm
    yaw = math.degrees(math.atan2(fx, fz))
    pitch = math.degrees(math.atan2(fy, math.hypot(fx, fz)))
    return yaw, pitch


def angles_from_landmarks(
    nose: tuple[float, float],
    eye_left: tuple[float, float],
    eye_right: tuple[float, float],
    chin: tuple[float, float],
    neutral_pitch_ratio: float = FALLBACKS["neutral_pitch_ratio"],
) -> tuple[float, float]:
    """Rough (yaw, pitch) in degrees from 2D landmark geometry (used without a matrix).

    Yaw: sideways offset of the nose tip from the eye midpoint, relative to half the
    eye distance. Pitch: where the nose tip sits between the eye line and the chin,
    relative to its frontal position. Both are approximations of head pose.
    """
    mid = ((eye_left[0] + eye_right[0]) / 2, (eye_left[1] + eye_right[1]) / 2)
    half_eyes = math.dist(eye_left, eye_right) / 2
    if half_eyes == 0:
        raise ValueError("eye landmarks coincide")
    yaw = math.degrees(math.asin(max(-1.0, min(1.0, (nose[0] - mid[0]) / half_eyes))))
    face_h = math.dist(mid, chin)
    if face_h == 0:
        raise ValueError("eye midpoint and chin coincide")
    ratio = (nose[1] - mid[1]) / face_h
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, (ratio - neutral_pitch_ratio) * 2))))
    return yaw, pitch


def head_crop_box(
    points: dict[str, tuple[float, float, float]],
    width: int,
    height: int,
    params: B3Params,
) -> tuple[int, int, int, int] | None:
    """Square crop (x0, y0, x1, y1, pixels) around the head from pose landmarks.

    ``points`` maps names (nose, left_eye, right_eye, left_ear, right_ear, left_shoulder,
    right_shoulder) to normalised (x, y, visibility). Head size comes from the ear and eye
    spacing, or the shoulder width when those are unreliable. Returns None when no head
    point is visible enough. Pure and deterministic; the box is clipped to the image.
    """
    if width <= 0 or height <= 0:
        return None

    def px(name: str) -> tuple[float, float] | None:
        p = points.get(name)
        if p is None or p[2] < params.head_min_visibility:
            return None
        return p[0] * width, p[1] * height

    head_names = ("nose", "left_eye", "right_eye", "left_ear", "right_ear")
    head = [q for q in (px(n) for n in head_names) if q]
    if not head:
        return None
    cx = sum(q[0] for q in head) / len(head)
    cy = sum(q[1] for q in head) / len(head)
    sizes: list[float] = []
    for a, b, k in (("left_ear", "right_ear", 1.0), ("left_eye", "right_eye", 2.2)):
        pa, pb = px(a), px(b)
        if pa and pb:
            sizes.append(math.dist(pa, pb) * k)
    sa, sb = px("left_shoulder"), px("right_shoulder")
    if sa and sb:
        sizes.append(math.dist(sa, sb) * 0.55)
    if not sizes:
        return None
    side = max(max(sizes) * params.head_crop_margin, params.head_crop_min_px)
    s = min(round(side), width, height)
    if s <= 0:
        return None
    x0 = max(0, min(round(cx - s / 2), width - s))
    y0 = max(0, min(round(cy - s / 2), height - s))
    return x0, y0, x0 + s, y0 + s


def is_facing(sample: HeadSample, params: B3Params) -> bool:
    if not sample.face_found:
        return False
    assert sample.yaw_deg is not None and sample.pitch_deg is not None
    return (
        abs(sample.yaw_deg) <= params.yaw_tolerance_deg
        and abs(sample.pitch_deg) <= params.pitch_tolerance_deg
    )


def shares(samples: Sequence[HeadSample], params: B3Params) -> dict[str, Any]:
    """Facing share is out of frames with a face; no-face share is out of all frames."""
    n = len(samples)
    found = [s for s in samples if s.face_found]
    facing = sum(1 for s in found if is_facing(s, params))
    return {
        "samples": n,
        "face_samples": len(found),
        "facing_share": (facing / len(found)) if found else None,
        "no_face_share": ((n - len(found)) / n) if n else None,
    }


def timeline(samples: Sequence[HeadSample], params: B3Params) -> list[dict[str, Any]]:
    """Fixed-width bins (default 5 s) with the same shares per bin; empty bins omitted."""
    acc: dict[int, list[HeadSample]] = {}
    for s in samples:
        acc.setdefault(int(s.t // params.bin_s), []).append(s)
    return [
        {"t_start": i * params.bin_s, "t_end": (i + 1) * params.bin_s, **shares(v, params)}
        for i, v in sorted(acc.items())
    ]


def _round(v: float | None) -> float | None:
    return None if v is None else round(v, 4)


def build_events(
    samples: Sequence[HeadSample],
    params: B3Params,
    pipeline_version: str,
    config_hash: str,
) -> list[Event]:
    """Section 4.3 B3 events at M2: one summary plus a 5 s timeline of windows."""
    if not samples:
        return []
    ordered = sorted(samples, key=lambda s: s.t)

    def make(i: int, t0: float, t1: float, kind: str, sh: dict[str, Any]) -> Event:
        return Event(
            id=f"{METRIC}-{i:04d}",
            metric=METRIC,
            t_start=t0,
            t_end=t1,
            value={
                "kind": kind,
                "facing_share": _round(sh["facing_share"]),
                "no_face_share": _round(sh["no_face_share"]),
                "samples": sh["samples"],
                "face_samples": sh["face_samples"],
                "unit": "share_of_sampled_frames",
                "yaw_tolerance_deg": params.yaw_tolerance_deg,
                "pitch_tolerance_deg": params.pitch_tolerance_deg,
            },
            evidence_tier=EVIDENCE_TIER,
            measurement_status="M2",
            display="experimental",
            caveat_key=CAVEAT_KEY,
            pipeline_version=pipeline_version,
            config_hash=config_hash,
        )

    events = [make(0, ordered[0].t, ordered[-1].t, "summary", shares(ordered, params))]
    for i, b in enumerate(timeline(ordered, params), start=1):
        events.append(make(i, b["t_start"], b["t_end"], "window", b))
    return events


def analyze_samples(
    samples: Sequence[HeadSample], cfg: dict[str, Any], config_hash: str
) -> list[Event]:
    return build_events(
        samples, B3Params.from_config(cfg), str(cfg.get("pipeline_version", "")), config_hash
    )


# ------------------------------------------------------------- MediaPipe (lazy)

# Face Mesh indices: nose tip, outer eye corners (subject's right, left), chin.
_NOSE, _EYE_A, _EYE_B, _CHIN = 1, 33, 263, 152


def _angles_from_result(res: Any, params: B3Params) -> tuple[float, float] | None:
    if not res.face_landmarks:
        return None
    mats = getattr(res, "facial_transformation_matrixes", None)
    if mats:
        return angles_from_matrix([list(map(float, row)) for row in mats[0]])
    lm = res.face_landmarks[0]

    def xy(i: int) -> tuple[float, float]:
        return float(lm[i].x), float(lm[i].y)

    return angles_from_landmarks(
        xy(_NOSE), xy(_EYE_A), xy(_EYE_B), xy(_CHIN), params.neutral_pitch_ratio
    )


_POSE_IDX = {
    "nose": 0,
    "left_eye": 2,
    "right_eye": 5,
    "left_ear": 7,
    "right_ear": 8,
    "left_shoulder": 11,
    "right_shoulder": 12,
}


class _HeadCropRetry:
    """Second pass for frames where the full-frame face pass found nothing.

    Finds the head with the pose landmarker (same model B1 uses), crops and upscales it,
    then runs the face landmarker on the crop. Yaw and pitch do not depend on scale or
    offset, so no mapping back to full-frame coordinates is needed. Models load lazily on
    the first miss and only run on missed frames.
    """

    def __init__(self, owner: MediaPipeFaceLandmarker) -> None:
        self.owner = owner
        self._pose: Any = None
        self._face: Any = None

    def _load(self) -> None:
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision

        from coach.analyzers.gesture import POSE_MODEL

        d = Path(self.owner.models_dir)
        if not (d / POSE_MODEL).is_file():
            raise FileNotFoundError(f"landmark model file missing: {POSE_MODEL}")
        pose = vision.PoseLandmarker.create_from_options(
            vision.PoseLandmarkerOptions(
                base_options=mpp.BaseOptions(model_asset_path=str(d / POSE_MODEL)),
                running_mode=vision.RunningMode.IMAGE,
                num_poses=1,
            )
        )
        try:
            face = vision.FaceLandmarker.create_from_options(
                vision.FaceLandmarkerOptions(
                    base_options=mpp.BaseOptions(model_asset_path=str(d / FACE_MODEL)),
                    running_mode=vision.RunningMode.IMAGE,
                    num_faces=1,
                    output_facial_transformation_matrixes=True,
                )
            )
        except Exception:
            pose.close()
            raise
        self._pose, self._face = pose, face

    def angles(self, rgb: Any) -> tuple[float, float] | None:
        import cv2
        import mediapipe as mp
        import numpy as np

        params = self.owner.params
        if self._pose is None:
            try:
                self._load()
            except Exception:  # noqa: BLE001
                self._pose = False  # models unavailable: skip the retry for the rest of the run
        if not self._pose:
            return None
        h, w = rgb.shape[:2]
        res = self._pose.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        if not res.pose_landmarks:
            return None
        pl = res.pose_landmarks[0]

        def vis(lm: Any) -> float:
            v = getattr(lm, "visibility", None)
            return 1.0 if v is None else float(v)

        pts = {k: (float(pl[i].x), float(pl[i].y), vis(pl[i])) for k, i in _POSE_IDX.items()}
        box = head_crop_box(pts, w, h, params)
        if box is None:
            return None
        x0, y0, x1, y1 = box
        crop = rgb[y0:y1, x0:x1]
        side = x1 - x0
        if side <= 0:
            return None
        scale = params.head_crop_target_px / side
        if scale > 1.0:
            n = round(side * scale)
            crop = cv2.resize(crop, (n, n), interpolation=cv2.INTER_CUBIC)
        crop = np.ascontiguousarray(crop)
        out = self._face.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=crop))
        return _angles_from_result(out, params)

    def close(self) -> None:
        for m in (self._pose, self._face):
            if m:
                m.close()


class MediaPipeFaceLandmarker:
    """Face Landmarker wrapper. Needs the optional ``vision`` extra and the model file."""

    def __init__(
        self,
        models_dir: str | os.PathLike[str] | None = None,
        cfg: dict[str, Any] | None = None,
    ) -> None:
        self.models_dir = resolve_models_dir(models_dir)
        self.cfg = cfg or {}
        self.params = B3Params.from_config(self.cfg)
        if not (self.models_dir / FACE_MODEL).is_file():
            raise FileNotFoundError(f"landmark model file missing: {FACE_MODEL}")

    def _run(self, images: Iterable[tuple[float, Any]]) -> list[HeadSample]:
        import mediapipe as mp
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision

        options = vision.FaceLandmarkerOptions(
            base_options=mpp.BaseOptions(model_asset_path=str(Path(self.models_dir) / FACE_MODEL)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_facial_transformation_matrixes=True,
        )
        landmarker = vision.FaceLandmarker.create_from_options(options)
        out: list[HeadSample] = []
        retry = _HeadCropRetry(self) if self.params.head_crop_enabled else None
        try:
            for t, rgb in images:
                img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                angles = _angles_from_result(
                    landmarker.detect_for_video(img, int(t * 1000)), self.params
                )
                if angles is None and retry is not None:
                    angles = retry.angles(rgb)
                out.append(HeadSample(t) if angles is None else HeadSample(t, angles[0], angles[1]))
        finally:
            landmarker.close()
            if retry is not None:
                retry.close()
        return out

    def extract_video(self, video_path: str, sample_fps: float | None = None) -> list[HeadSample]:
        """Sample frames at ``sample_fps`` like gesture.py. Frames are discarded after use."""
        import cv2

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError("cannot open video for landmark extraction")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, round(fps / (sample_fps or self.params.sample_fps)))

        def frames():
            idx = 0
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

    def track_video(
        self, video_path: str, config_hash: str = ""
    ) -> tuple[list[HeadSample], list[Event]]:
        samples = self.extract_video(video_path)
        return samples, analyze_samples(samples, self.cfg, config_hash)

    def track(
        self,
        frames: tuple[FrameRef, ...],
        load_image: Callable[[FrameRef], Any] | None = None,
    ) -> list[HeadSample]:
        """Slot D style entry point. ``load_image`` maps a FrameRef to an RGB array."""
        if load_image is None:
            raise ValueError("a frame loader is required to read pixels for Slot D")
        return self._run((f.t, load_image(f)) for f in frames)
