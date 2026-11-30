import math

from coach.analyzers.loudness import loudness_events, to_dbfs, window_stats
from coach.config import load_config
from coach.schemas import Event
from coach.slots import AudioClip

CFG, HASH = load_config()
CFG = {
    **CFG,
    "S5": {
        "window_s": 1.0,
        "silence_dbfs": -55.0,
        "low_level_dbfs": -35.0,
        "clip_level": 0.999,
        "clip_ratio_flag": 0.001,
        "min_low_stretch_s": 3.0,
    },
}
RATE = 1000


def tone(seconds: float, amp: float) -> list[float]:
    n = int(seconds * RATE)
    return [amp * math.sin(2 * math.pi * 50 * i / RATE) for i in range(n)]


def run(samples: list[float]):
    return loudness_events(AudioClip(tuple(samples), RATE), CFG, HASH)


def summary(events):
    assert events[-1].value["kind"] == "summary"
    return events[-1].value


def test_dbfs_helpers():
    assert to_dbfs(1.0) == 0.0
    assert abs(to_dbfs(0.1) + 20.0) < 1e-9
    assert to_dbfs(0.0) == -120.0
    rms, peak, clip = window_stats([0.5, -0.5, 0.5, -0.5], 0.999)
    assert abs(rms - to_dbfs(0.5)) < 1e-9 and clip == 0.0 and abs(peak - to_dbfs(0.5)) < 1e-9


def test_normal_audio_has_no_flags():
    ev = run(tone(6, 0.3))
    assert len(ev) == 7
    s = summary(ev)
    assert s["flags"] == [] and s["clip_ratio"] == 0.0
    assert -14.0 < s["median_speech_dbfs"] < -12.0  # 0.3 / sqrt(2) = -13.5 dBFS
    for e in ev:
        assert isinstance(e, Event)
        assert e.metric == "S5" and e.measurement_status == "M2" and e.evidence_tier == "E4"
        assert e.caveat_key == "loudness_audibility"


def test_clipped_audio_flagged():
    samples = [max(-1.0, min(1.0, x * 8)) for x in tone(4, 0.3)]
    s = summary(run(samples))
    assert "clipping" in s["flags"]
    assert s["clip_ratio"] > 0.1 and s["clipped_windows"] == 4


def test_quiet_stretch_flagged_and_pauses_excluded():
    samples = tone(3, 0.3) + tone(5, 0.005) + [0.0] * (3 * RATE) + tone(2, 0.3)
    ev = run(samples)
    s = summary(ev)
    assert s["low_level_stretches"] == [{"t_start": 3.0, "t_end": 8.0}]
    assert "low_level" in s["flags"]
    pauses = [e for e in ev[:-1] if e.value["is_pause"]]
    assert len(pauses) == 3  # silence is a pause, not quiet speech
    assert s["speech_windows"] == 10


def test_short_quiet_run_not_flagged():
    s = summary(run(tone(3, 0.3) + tone(2, 0.005) + tone(3, 0.3)))
    assert s["low_level_stretches"] == [] and s["flags"] == []


def test_silence_and_empty():
    s = summary(run([0.0] * (3 * RATE)))
    assert s["speech_windows"] == 0 and "median_speech_dbfs" not in s and s["flags"] == []
    assert run([]) == []


def test_no_targets_or_grades_in_values():
    text = " ".join(str(e.value) for e in run(tone(4, 0.3))).lower()
    for word in ("good", "bad", "poor", "aim"):
        assert word not in text
