"""B1 gesture energy tests on synthetic landmark arrays."""

from __future__ import annotations

import math
import os
import re
from pathlib import Path

import pytest

from coach.analyzers import gesture
from coach.analyzers.framing_gate import FrameLandmarks, Landmark, evaluate
from coach.analyzers.gesture import (
    B1Params,
    analyze_frames,
    build_events,
    energy_bins,
    to_track,
)
from coach.config import load_config

FPS = 5.0
PARAMS = B1Params(sample_fps=FPS, bin_s=5.0, smooth_tau_s=0.0, max_gap_factor=2.5)


def frames(n=100, fps=FPS, amp=0.0, freq=0.5, shoulder=0.2):
    """Both wrists oscillate horizontally with amplitude ``amp`` (image widths)."""
    out = []
    for i in range(n):
        t = i / fps
        dx = amp * math.sin(2 * math.pi * freq * t)
        ls = Landmark(0.5 - shoulder / 2, 0.4, 0.99)
        rs = Landmark(0.5 + shoulder / 2, 0.4, 0.99)
        out.append(
            FrameLandmarks(
                t, True, ls, rs, Landmark(0.35 + dx, 0.7, 0.9), Landmark(0.65 - dx, 0.7, 0.9)
            )
        )
    return out


def mean_energy(fl, params=PARAMS):
    d = evaluate(fl)
    assert d.framing_ok
    bins = energy_bins(to_track(fl, d), params)
    return sum(b["energy"] for b in bins) / len(bins)


def test_energy_zero_for_static_landmarks():
    d = evaluate(frames(amp=0.0))
    bins = energy_bins(to_track(frames(amp=0.0), d), PARAMS)
    assert bins and all(b["energy"] == pytest.approx(0.0) for b in bins)


def test_energy_scales_with_motion():
    small = mean_energy(frames(amp=0.02))
    large = mean_energy(frames(amp=0.04))
    assert small > 0
    assert large == pytest.approx(2 * small, rel=0.05)


def test_energy_normalised_by_shoulder_width():
    narrow = mean_energy(frames(amp=0.03, shoulder=0.1))
    wide = mean_energy(frames(amp=0.03, shoulder=0.2))
    assert narrow == pytest.approx(2 * wide, rel=0.05)


def test_frame_rate_aware_smoothing():
    p5 = B1Params(sample_fps=5.0, bin_s=5.0, smooth_tau_s=0.5, max_gap_factor=2.5)
    p10 = B1Params(sample_fps=10.0, bin_s=5.0, smooth_tau_s=0.5, max_gap_factor=2.5)
    low = mean_energy(frames(n=100, fps=5.0, amp=0.02, freq=0.2), p5)
    high = mean_energy(frames(n=200, fps=10.0, amp=0.02, freq=0.2), p10)
    assert low == pytest.approx(high, rel=0.1)


def test_gaps_are_not_bridged():
    fl = frames(amp=0.03)
    fl = [f for f in fl if not (40 <= f.t < 60)]  # 20 s gap
    d = evaluate(fl)
    bins = energy_bins(to_track(fl, d), PARAMS)
    assert all(not (40 <= b["t_start"] < 60) for b in bins)


def test_events_are_m2_with_caveat_and_no_gate_pass_means_none():
    cfg, h = load_config()
    d, _track, events = analyze_frames(frames(amp=0.03), cfg, h)
    assert d.framing_ok and events
    e = events[0]
    assert (e.metric, e.measurement_status, e.evidence_tier) == ("B1", "M2", "E2")
    assert e.caveat_key in cfg["caveats"]
    assert e.config_hash == h

    below = [
        FrameLandmarks(f.t, True, f.left_shoulder, f.right_shoulder,
                       Landmark(0.3, 1.4, 0.9), Landmark(0.7, 1.4, 0.9))
        for f in frames(amp=0.03)
    ]
    d2, track2, events2 = analyze_frames(below, cfg, h)
    assert not d2.framing_ok and events2 == [] and track2.samples == ()
    assert d2.exclusion and d2.exclusion["metric"] == "B1"
    assert build_events(track2, B1Params.from_config(cfg), "v", h) == []


def test_params_fall_back_when_config_keys_missing():
    p = B1Params.from_config({"B1": {"bin_s": 2}})
    assert p.bin_s == 2.0 and p.smooth_tau_s == gesture.FALLBACKS["smooth_tau_s"]


def test_module_has_no_face_or_emotion_code():
    src = Path(gesture.__file__).read_text(encoding="utf-8").lower()
    banned = [r"\bface", r"emotion", r"identity", r"demograph", r"recogni", r"\bage\b", r"gender"]
    hits = [b for b in banned if re.search(b, src)]
    assert hits == []


def test_models_dir_explicit_argument_wins(monkeypatch, tmp_path):
    monkeypatch.setenv(gesture.MODELS_DIR_ENV, str(tmp_path / "env"))
    assert gesture.resolve_models_dir(tmp_path / "arg") == tmp_path / "arg"


def test_models_dir_env_beats_default(monkeypatch, tmp_path):
    monkeypatch.setenv(gesture.MODELS_DIR_ENV, str(tmp_path / "env"))
    assert gesture.resolve_models_dir() == tmp_path / "env"


def test_models_dir_defaults_to_installer_folder(monkeypatch, tmp_path):
    from coach.models import download

    monkeypatch.delenv(gesture.MODELS_DIR_ENV, raising=False)
    monkeypatch.setattr(download, "user_data_dir", lambda: tmp_path)
    assert gesture.resolve_models_dir() == tmp_path / "models"
    assert gesture.resolve_models_dir() == download.default_models_dir()


def test_landmarker_finds_model_files_in_default_folder(monkeypatch, tmp_path):
    from coach.models import download

    monkeypatch.delenv(gesture.MODELS_DIR_ENV, raising=False)
    monkeypatch.setattr(download, "user_data_dir", lambda: tmp_path)
    models = tmp_path / "models"
    models.mkdir()
    (models / gesture.POSE_MODEL).write_bytes(b"x")
    (models / gesture.HANDS_MODEL).write_bytes(b"x")
    assert gesture.MediaPipeLandmarker().models_dir == models


@pytest.mark.slow
def test_real_models_on_local_clip():
    models = os.environ.get(gesture.MODELS_DIR_ENV)
    clip = os.environ.get("COACH_TEST_VIDEO")
    if not models or not clip:
        pytest.skip("set COACH_MODELS_DIR and COACH_TEST_VIDEO to run")
    cfg, h = load_config()
    d, _, events = gesture.MediaPipeLandmarker(models, cfg).track_video(clip, h)
    assert d.framing_ok or events == []
