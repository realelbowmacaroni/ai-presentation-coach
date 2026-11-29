import copy
import json

import pytest

from coach.analyzers.speech_timing import (
    find_pauses,
    pace_events,
    pause_buckets,
    pause_events,
)
from coach.config import load_config
from coach.slots import Word

CFG, HASH = load_config()


def _words(n, per_s=2.0, start=0.0, gap_after=None):
    """n words, ``per_s`` per second, each lasting 0.2 s."""
    out = []
    for i in range(n):
        t = start + i / per_s
        out.append(Word(text=f"w{i}", t0=t, t1=t + 0.2))
    return out


def test_wpm_on_known_fixture():
    # 2 words per second for 60 s = 120 wpm in every window.
    words = _words(120)
    ev = pace_events(words, 60.0, CFG, HASH)
    windows = [e for e in ev if e.value["kind"] == "window"]
    assert windows and all(e.value["wpm"] == 120.0 for e in windows)
    assert all(e.value["relative_to_median"] == 1.0 for e in windows)
    summary = ev[-1].value
    assert summary["overall_wpm"] == 120.0 and summary["median_wpm"] == 120.0


def test_short_talk_uses_single_window():
    ev = pace_events(_words(10), 10.0, CFG, HASH)
    windows = [e for e in ev if e.value["kind"] == "window"]
    assert len(windows) == 1
    assert (windows[0].t_start, windows[0].t_end) == (0.0, 10.0)
    assert windows[0].value["wpm"] == 60.0


def test_relative_to_own_median_and_extreme_flags():
    s1 = CFG["S1"]
    fast = _words(120, per_s=4.0)  # 0-30 s at 240 wpm
    slow = _words(30, per_s=1.0, start=30.0)  # 30-60 s at 60 wpm
    ev = pace_events(fast + slow, 60.0, CFG, HASH)
    windows = [e for e in ev if e.value["kind"] == "window"]
    flags = {f for e in windows for f in e.value["flags"]}
    assert "window_above_extreme_high" in flags and 240 > s1["extreme_high_wpm"]
    assert "window_below_extreme_low" in flags and 60 < s1["extreme_low_wpm"]


def test_pause_detection_threshold_from_config():
    words = [Word("a", 0.0, 0.5), Word("b", 0.9, 1.2), Word("c", 2.4, 2.8)]  # gaps 0.4, 1.2
    ev = pause_events(words, 3.0, CFG, HASH)
    pauses = [e for e in ev if e.value["kind"] == "pause"]
    assert len(pauses) == 2 and ev[-1].value["count"] == 2
    assert pauses[1].value["pause_s"] == pytest.approx(1.2)

    cfg2 = copy.deepcopy(CFG)
    cfg2["S2"]["min_pause_s"] = 1.0
    ev2 = pause_events(words, 3.0, cfg2, HASH)
    assert [e.value["pause_s"] for e in ev2 if e.value["kind"] == "pause"] == [pytest.approx(1.2)]
    assert ev2[-1].value["min_pause_s"] == 1.0

    assert find_pauses(words, 5.0) == []


def test_pause_buckets_open_ended():
    ps = [{"dur": 0.3}, {"dur": 0.6}, {"dur": 5.0}]
    b = pause_buckets(ps, [0.25, 0.5, 1.0, 2.0, 4.0])
    assert b["0.25-0.5s"] == 1 and b["0.5-1s"] == 1 and b[">=4s"] == 1


def test_events_are_m2_e4_and_schema_valid():
    words = _words(60) + [Word("z", 40.0, 40.3)]
    for e in pace_events(words, 41.0, CFG, HASH) + pause_events(words, 41.0, CFG, HASH):
        assert e.measurement_status == "M2" and e.evidence_tier == "E4"
        assert e.config_hash == HASH and e.pipeline_version == CFG["pipeline_version"]
        assert e.caveat_key in CFG["caveats"]


def test_no_target_wpm_in_output():
    words = _words(200)
    ev = pace_events(words, 100.0, CFG, HASH) + pause_events(words, 100.0, CFG, HASH)
    text = json.dumps([e.value for e in ev]).lower()
    for banned in ("target", "aim", "good", "bad", "poor", "ideal", "optimal"):
        assert banned not in text


def test_empty_inputs():
    assert pace_events([], 0.0, CFG, HASH) == []
    ev = pause_events([], 10.0, CFG, HASH)
    assert len(ev) == 1 and ev[0].value["count"] == 0
