"""B3 facing-the-camera proxy: pure maths on synthetic data, one slow real-model test."""

from __future__ import annotations

import math
import os
from pathlib import Path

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
