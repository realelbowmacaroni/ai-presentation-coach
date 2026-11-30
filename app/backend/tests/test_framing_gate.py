"""Framing gate tests on synthetic landmark fixtures."""

from __future__ import annotations

import pytest

from coach.analyzers.framing_gate import (
    REASON_NO_UPPER_BODY,
    REASON_TOO_FEW_FRAMES,
    REASON_WRISTS_NOT_VISIBLE,
    FrameLandmarks,
    GateParams,
    Landmark,
    evaluate,
    to_landmark_track,
)
from coach.config import load_config

N = 100


def frame(t, wrists=True, shoulders=True, person=True, wrist_vis=0.9, wrist_xy=(0.3, 0.7)):
    lw = Landmark(wrist_xy[0], wrist_xy[1], wrist_vis) if wrists else None
    rw = Landmark(1 - wrist_xy[0], wrist_xy[1], wrist_vis) if wrists else None
    ls = Landmark(0.4, 0.4, 0.99) if shoulders else None
    rs = Landmark(0.6, 0.4, 0.99) if shoulders else None
    return FrameLandmarks(t, person, ls, rs, lw, rw)


def full_body():
    return [frame(i * 0.2) for i in range(N)]


def pip_corner():
    # Small corner webcam: shoulders cropped, wrists extrapolated below the frame.
    return [frame(i * 0.2, shoulders=False, wrist_xy=(0.3, 1.4), wrist_vis=0.2) for i in range(N)]


def screen_only():
    return [FrameLandmarks(i * 0.2, person_detected=False) for i in range(N)]


def chest_up_hands_below():
    # Shoulders visible, wrists extrapolated off-frame with high reported visibility.
    return [frame(i * 0.2, wrist_xy=(0.3, 1.3), wrist_vis=0.9) for i in range(N)]


def test_pip_corner_skips_b1_with_reason():
    d = evaluate(pip_corner())
    assert not d.framing_ok
    assert d.reason == REASON_NO_UPPER_BODY
    assert d.exclusion == {"metric": "B1", "reason": REASON_NO_UPPER_BODY}


def test_screen_only_skips_b1():
    d = evaluate(screen_only())
    assert not d.framing_ok
    assert d.exclusion is not None


def test_full_body_runs_b1():
    frames = full_body()
    d = evaluate(frames)
    assert d.framing_ok and d.reason is None and d.exclusion is None
    track = to_landmark_track(frames, d)
    assert track.framing_ok and len(track.samples) == N
    assert track.samples[0].shoulder_width == pytest.approx(0.2)


def test_offscreen_wrists_skip_even_with_high_visibility():
    d = evaluate(chest_up_hands_below())
    assert not d.framing_ok and d.reason == REASON_WRISTS_NOT_VISIBLE


def test_low_visibility_wrists_skip():
    d = evaluate([frame(i * 0.2, wrist_vis=0.1) for i in range(N)])
    assert d.reason == REASON_WRISTS_NOT_VISIBLE


def test_too_few_frames_skips():
    d = evaluate(full_body()[:5])
    assert d.reason == REASON_TOO_FEW_FRAMES


def test_share_threshold_boundary():
    # 3 of every 5 frames usable is exactly the 0.6 share of upper-body frames.
    frames = [frame(i * 0.2, wrists=(i % 5 < 3)) for i in range(N)]
    assert evaluate(frames).framing_ok
    worse = [frame(i * 0.2, wrists=(i % 5 < 2)) for i in range(N)]
    d = evaluate(worse)
    assert not d.framing_ok and d.reason == REASON_WRISTS_NOT_VISIBLE


def test_only_passing_frames_kept_in_track():
    frames = [frame(i * 0.2, wrists=(i % 5 < 3)) for i in range(N)]
    d = evaluate(frames)
    track = to_landmark_track(frames, d)
    assert len(track.samples) == N * 3 // 5


def cutaway_footage(speaker_share=0.6, wrists=True):
    """Edited footage: speaker shots cut with audience or slide shots (no person)."""
    out = []
    for i in range(N):
        if i % 10 < speaker_share * 10:
            out.append(frame(i * 0.2, wrists=wrists))
        else:
            out.append(FrameLandmarks(i * 0.2, person_detected=False))
    return out


def test_cutaways_do_not_count_against_the_wrist_share():
    # 60 percent speaker shots with wrists usable: 0.6 of all frames, 1.0 of speaker frames.
    d = evaluate(cutaway_footage(0.6))
    assert d.framing_ok
    assert d.upper_body_share == pytest.approx(0.6) and d.wrist_share == pytest.approx(1.0)


def test_cutaways_with_hidden_wrists_still_skip():
    d = evaluate(cutaway_footage(0.6, wrists=False))
    assert not d.framing_ok and d.reason == REASON_WRISTS_NOT_VISIBLE


def test_mostly_zero_body_footage_still_skips():
    # Speaker visible on only 20 percent of frames: a slide or screen clip, not a speaker clip.
    d = evaluate(cutaway_footage(0.2))
    assert not d.framing_ok and d.reason == REASON_NO_UPPER_BODY


def test_corner_webcam_with_a_few_lucky_frames_skips():
    # Face bubble: shoulders in frame, wrists only rarely inside the frame.
    frames = [frame(i * 0.2, wrists=(i % 25 == 0)) for i in range(N)]
    d = evaluate(frames)
    assert not d.framing_ok and d.reason == REASON_WRISTS_NOT_VISIBLE


def test_absolute_usable_frame_floor():
    # Perfect wrist share, but fewer than min_usable_frames usable frames.
    p = GateParams.from_config({"framing_gate": {"min_sample_frames": 5}})
    frames = full_body()[: p.min_usable_frames - 1]
    d = evaluate(frames, p)
    assert not d.framing_ok and d.reason == REASON_WRISTS_NOT_VISIBLE
    assert evaluate(full_body()[: p.min_usable_frames], p).framing_ok


def test_skip_never_emits_zero_events():
    for frames in (pip_corner(), screen_only(), chest_up_hands_below()):
        d = evaluate(frames)
        assert not d.framing_ok
        zeros = [{"metric": "B1", "value": {"energy": 0.0}}]
        assert d.filter_events(zeros) == []
        assert to_landmark_track(frames, d).samples == ()
    assert evaluate(full_body()).filter_events([1]) == [1]


def test_params_read_config_with_fallbacks():
    cfg, _ = load_config()
    p = GateParams.from_config(cfg)
    assert p.min_sample_frames == cfg["framing_gate"]["min_sample_frames"]
    assert p.wrist_visibility == 0.5  # fallback: key absent from the config
    custom = GateParams.from_config({"framing_gate": {"min_sample_frames": 3, "min_usable_frames": 3}})
    assert custom.min_sample_frames == 3 and custom.min_wrist_share == 0.6
    assert len(evaluate(full_body()[:5], custom).passing_times) == 5
