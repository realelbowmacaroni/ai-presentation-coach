"""B3 facing-the-camera proxy: pure maths on synthetic data, one slow real-model test."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from coach.analyzers import facing
from coach.analyzers.facing import (
    B3Params,
    HeadSample,
    angles_from_landmarks,
    angles_from_matrix,
    build_events,
    is_facing,
    shares,
    timeline,
)
from coach.analyzers.gesture import MODELS_DIR_ENV
from coach.config import load_config
from coach.schemas import Event

PARAMS = B3Params(
    sample_fps=5.0,
    bin_s=5.0,
    yaw_tolerance_deg=25.0,
    pitch_tolerance_deg=20.0,
    neutral_pitch_ratio=0.45,
)


def rot(yaw_deg: float, pitch_deg: float, scale: float = 1.0):
    """Pitch about x applied first, then yaw about y; the face axis is column 2."""
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    ry = [[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]]
    rx = [[1, 0, 0], [0, math.cos(p), math.sin(p)], [0, -math.sin(p), math.cos(p)]]
    m = [[sum(ry[i][k] * rx[k][j] for k in range(3)) * scale for j in range(3)] for i in range(3)]
    return [[*row, 0.0] for row in m] + [[0.0, 0.0, 0.0, 1.0]]


def test_matrix_identity_is_frontal():
    yaw, pitch = angles_from_matrix(rot(0, 0))
    assert yaw == pytest.approx(0, abs=1e-9)
    assert pitch == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("yaw,pitch", [(30, 0), (-40, 10), (10, -15), (0, 25)])
def test_matrix_recovers_angles_and_ignores_scale(yaw, pitch):
    got_yaw, got_pitch = angles_from_matrix(rot(yaw, pitch, scale=7.5))
    assert got_yaw == pytest.approx(yaw, abs=1e-6)
    assert got_pitch == pytest.approx(pitch, abs=1e-6)


def test_degenerate_matrix_raises():
    with pytest.raises(ValueError):
        angles_from_matrix([[0, 0, 0], [0, 0, 0], [0, 0, 0]])


def test_landmarks_frontal_and_turned():
    eye_l, eye_r, chin = (0.4, 0.4), (0.6, 0.4), (0.5, 0.8)
    yaw, pitch = angles_from_landmarks((0.5, 0.58), eye_l, eye_r, chin, 0.45)
    assert abs(yaw) < 1e-6 and abs(pitch) < 1e-6
    yaw, _ = angles_from_landmarks((0.55, 0.58), eye_l, eye_r, chin, 0.45)
    assert yaw == pytest.approx(math.degrees(math.asin(0.5)), abs=1e-6)
    yaw_other, _ = angles_from_landmarks((0.45, 0.58), eye_l, eye_r, chin, 0.45)
    assert yaw_other == pytest.approx(-yaw)
    _, down = angles_from_landmarks((0.5, 0.64), eye_l, eye_r, chin, 0.45)
    _, up = angles_from_landmarks((0.5, 0.52), eye_l, eye_r, chin, 0.45)
    assert down > 0 > up


def test_landmarks_degenerate_raises():
    with pytest.raises(ValueError):
        angles_from_landmarks((0.5, 0.5), (0.4, 0.4), (0.4, 0.4), (0.5, 0.8))


def test_tolerance_edges():
    assert is_facing(HeadSample(0, 25.0, 20.0), PARAMS)
    assert is_facing(HeadSample(0, -25.0, -20.0), PARAMS)
    assert not is_facing(HeadSample(0, 25.1, 0.0), PARAMS)
    assert not is_facing(HeadSample(0, 0.0, -20.1), PARAMS)


def test_no_face_is_not_looking_away():
    samples = [HeadSample(0, 0, 0), HeadSample(0.2), HeadSample(0.4), HeadSample(0.6, 60, 0)]
    sh = shares(samples, PARAMS)
    assert sh["facing_share"] == pytest.approx(0.5)  # 1 of the 2 frames that had a face
    assert sh["no_face_share"] == pytest.approx(0.5)  # 2 of 4 frames
    assert sh["face_samples"] == 2


def test_all_no_face_has_no_facing_share():
    sh = shares([HeadSample(0), HeadSample(0.2)], PARAMS)
    assert sh["facing_share"] is None
    assert sh["no_face_share"] == 1.0


def test_timeline_bins_are_five_seconds():
    samples = [HeadSample(t * 0.5, 0, 0) for t in range(10)] + [
        HeadSample(5 + t * 0.5, 60, 0) for t in range(10)
    ]
    bins = timeline(samples, PARAMS)
    assert [(b["t_start"], b["t_end"]) for b in bins] == [(0, 5), (5, 10)]
    assert bins[0]["facing_share"] == 1.0
    assert bins[1]["facing_share"] == 0.0


def test_events_are_schema_valid_and_report_no_face():
    samples = [HeadSample(t * 0.5, 0, 0) for t in range(6)] + [
        HeadSample(3 + t * 0.5) for t in range(6)
    ]
    events = build_events(samples, PARAMS, "0.1.0", "abc")
    assert events and all(isinstance(e, Event) for e in events)
    for e in events:
        Event.model_validate(e.model_dump())
        assert e.metric == "B3"
        assert e.measurement_status == "M2"
        assert e.display == "experimental"
        assert e.caveat_key == "facing_descriptive"
    summary = events[0]
    assert summary.value["kind"] == "summary"
    assert summary.value["no_face_share"] == pytest.approx(0.5)
    assert summary.value["facing_share"] == 1.0
    assert {e.value["kind"] for e in events[1:]} == {"window"}
    assert len({e.id for e in events}) == len(events)


def test_no_samples_no_events():
    assert build_events([], PARAMS, "v", "h") == []


def test_params_from_config_and_fallbacks():
    assert B3Params.from_config({}) == B3Params(**facing.FALLBACKS)
    p = B3Params.from_config({"B3": {"yaw_tolerance_deg": 10, "bin_s": 2}})
    assert p.yaw_tolerance_deg == 10.0 and p.bin_s == 2.0
    assert p.pitch_tolerance_deg == facing.FALLBACKS["pitch_tolerance_deg"]


def test_wording_makes_no_eye_contact_claims():
    text = Path(facing.__file__).read_text(encoding="utf-8").lower()
    assert "eye contact" not in text
    assert "emotion" not in text.replace("nothing about who the person is or how they feel", "")


@pytest.mark.slow
def test_real_model_on_local_clip():
    models = os.environ.get(MODELS_DIR_ENV)
    clip = os.environ.get("COACH_TEST_VIDEO")
    if not models or not clip:
        pytest.skip("set COACH_MODELS_DIR and COACH_TEST_VIDEO to run")
    cfg, h = load_config()
    samples, events = facing.MediaPipeFaceLandmarker(models, cfg).track_video(clip, h)
    assert samples and events
    summary = events[0].value
    print(f"B3 facing_share={summary['facing_share']} no_face_share={summary['no_face_share']}")
    assert 0.0 <= summary["no_face_share"] <= 1.0


# ---------------------------------------------------------------- head-crop retry


def _pt(x: float, y: float, v: float = 1.0) -> tuple[float, float, float]:
    return (x, y, v)


SMALL_HEAD = {
    "nose": _pt(0.85, 0.80),
    "left_eye": _pt(0.855, 0.79),
    "right_eye": _pt(0.845, 0.79),
    "left_ear": _pt(0.865, 0.795),
    "right_ear": _pt(0.835, 0.795),
    "left_shoulder": _pt(0.88, 0.9),
    "right_shoulder": _pt(0.82, 0.9),
}


def test_head_crop_box_is_square_centered_and_inside_frame():
    box = facing.head_crop_box(SMALL_HEAD, 1280, 720, PARAMS)
    assert box is not None
    x0, y0, x1, y1 = box
    assert x1 - x0 == y1 - y0 > 0
    assert 0 <= x0 and x1 <= 1280 and 0 <= y0 and y1 <= 720
    cx = (x0 + x1) / 2
    assert abs(cx - 0.85 * 1280) < 15
    assert x1 - x0 >= PARAMS.head_crop_min_px


def test_head_crop_box_clips_at_image_edge():
    pts = {k: _pt(0.999, 0.01) for k in ("nose", "left_eye", "right_eye")}
    pts["left_ear"], pts["right_ear"] = _pt(0.99, 0.01), _pt(1.0, 0.01)
    x0, y0, x1, y1 = facing.head_crop_box(pts, 1000, 500, PARAMS)
    assert x1 <= 1000 and y0 == 0 and x1 - x0 == y1 - y0


def test_head_crop_box_odd_frame_half_integer_side_stays_in_bounds():
    params = B3Params.from_config({"B3": {"head_crop_min_px": 101.5, "head_crop_margin": 1.0}})
    right_pts = {"nose": _pt(1.0, 0.5), "left_ear": _pt(0.99, 0.5), "right_ear": _pt(1.0, 0.5)}
    box = facing.head_crop_box(right_pts, 1001, 500, params)
    assert box is not None
    x0, y0, x1, y1 = box
    assert 0 <= x0 and x1 <= 1001 and 0 <= y0 and y1 <= 500
    assert x1 - x0 == y1 - y0 == 102

    bottom_pts = {"nose": _pt(0.5, 1.0), "left_ear": _pt(0.49, 1.0), "right_ear": _pt(0.51, 1.0)}
    box_h = facing.head_crop_box(bottom_pts, 500, 1001, params)
    assert box_h is not None
    bx0, by0, bx1, by1 = box_h
    assert 0 <= bx0 and bx1 <= 500 and 0 <= by0 and by1 <= 1001
    assert bx1 - bx0 == by1 - by0 == 102


def test_head_crop_box_ignores_low_visibility_and_needs_a_head_point():
    assert facing.head_crop_box({"nose": _pt(0.5, 0.5, 0.1)}, 640, 480, PARAMS) is None
    only_shoulders = {k: v for k, v in SMALL_HEAD.items() if "shoulder" in k}
    assert facing.head_crop_box(only_shoulders, 640, 480, PARAMS) is None
    nose_only = {"nose": _pt(0.5, 0.5)}
    assert facing.head_crop_box(nose_only, 640, 480, PARAMS) is None  # no size cue


def test_head_crop_params_come_from_config():
    p = B3Params.from_config(load_config()[0])
    assert p.head_crop_enabled and p.head_crop_margin > 1 and p.head_crop_target_px > 0


def test_head_crop_enabled_toggle_from_config():
    default_p = B3Params.from_config(load_config()[0])
    assert default_p.head_crop_enabled
    disabled_p = B3Params.from_config({"B3": {"head_crop_enabled": 0}})
    assert not disabled_p.head_crop_enabled


def test_head_crop_retry_load_closes_pose_if_face_init_fails(tmp_path, monkeypatch):
    from coach.analyzers.gesture import POSE_MODEL

    (tmp_path / POSE_MODEL).write_bytes(b"")
    closed = False

    class _FakePoseHandle:
        def close(self) -> None:
            nonlocal closed
            closed = True

    class _FakePoseLandmarker:
        @staticmethod
        def create_from_options(_opts):
            return _FakePoseHandle()

    class _FakeFaceLandmarker:
        @staticmethod
        def create_from_options(_opts):
            raise RuntimeError("face model load failed")

    fake_vision = SimpleNamespace(
        RunningMode=SimpleNamespace(IMAGE="IMAGE"),
        PoseLandmarkerOptions=lambda **kw: kw,
        FaceLandmarkerOptions=lambda **kw: kw,
        PoseLandmarker=_FakePoseLandmarker,
        FaceLandmarker=_FakeFaceLandmarker,
    )
    fake_python = SimpleNamespace(BaseOptions=lambda **kw: kw, vision=fake_vision)
    fake_tasks = SimpleNamespace(python=fake_python)
    fake_mp = SimpleNamespace(tasks=fake_tasks)

    monkeypatch.setitem(sys.modules, "mediapipe", fake_mp)
    monkeypatch.setitem(sys.modules, "mediapipe.tasks", fake_tasks)
    monkeypatch.setitem(sys.modules, "mediapipe.tasks.python", fake_python)
    monkeypatch.setitem(sys.modules, "mediapipe.tasks.python.vision", fake_vision)

    owner = SimpleNamespace(params=PARAMS, models_dir=tmp_path)
    retry = facing._HeadCropRetry(owner)
    with pytest.raises(RuntimeError, match="face model load failed"):
        retry._load()
    assert closed is True
    assert retry._pose is None
    assert retry._face is None


class _Lm:
    def __init__(self, x, y):
        self.x, self.y, self.visibility = x, y, 1.0


class _FakePose:
    def __init__(self, found: bool):
        self.found = found

    def detect(self, _img):
        r = SimpleNamespace(pose_landmarks=[])
        if self.found:
            lms = [_Lm(0.5, 0.5)] * 33
            for name, i in facing._POSE_IDX.items():
                lms[i] = _Lm(*SMALL_HEAD[name][:2])
            r.pose_landmarks = [lms]
        return r


class _FakeFace:
    def __init__(self):
        self.shapes: list[tuple[int, ...]] = []

    def detect(self, img):
        self.shapes.append(img.numpy_view().shape)

        return SimpleNamespace(
            face_landmarks=[object()], facial_transformation_matrixes=[rot(10, 5)]
        )


def _retry(pose_found: bool):
    pytest.importorskip("mediapipe")
    pytest.importorskip("cv2")
    import numpy as np

    owner = type("O", (), {"params": PARAMS, "models_dir": "."})()
    r = facing._HeadCropRetry(owner)
    r._pose, r._face = _FakePose(pose_found), _FakeFace()
    return r, np.zeros((720, 1280, 3), dtype=np.uint8)


def test_retry_upscales_crop_and_returns_angles():
    r, frame = _retry(True)
    angles = r.angles(frame)
    assert angles == pytest.approx((10.0, 5.0), abs=1e-6)
    h, w = r._face.shapes[0][:2]
    assert h == w == int(PARAMS.head_crop_target_px)


def test_retry_skips_face_pass_when_no_pose():
    r, frame = _retry(False)
    assert r.angles(frame) is None
    assert r._face.shapes == []
