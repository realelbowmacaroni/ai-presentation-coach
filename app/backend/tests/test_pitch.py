import math
from pathlib import Path

import pytest

from coach.analyzers.pitch import (
    ParselmouthProsody,
    hz_to_semitones,
    pitch_events,
    track_from_f0,
    voiced_only,
)
from coach.config import load_config
from coach.slots import AudioClip, SlotCProsody

CFG, HASH = load_config()


def test_adapter_satisfies_slot_c():
    assert isinstance(ParselmouthProsody(CFG), SlotCProsody)


def test_semitones_relative_to_own_median():
    times = [i * 0.01 for i in range(21)]
    f0 = [100.0] * 10 + [200.0] + [100.0] * 10  # median 100 Hz
    tr = track_from_f0(times, f0)
    assert tr.semitones[0] == pytest.approx(0.0)
    assert tr.semitones[10] == pytest.approx(12.0)
    # shifting the whole voice by an octave leaves the normalised track unchanged
    tr2 = track_from_f0(times, [x * 2 for x in f0])
    assert tr2.semitones == pytest.approx(tr.semitones)
    assert hz_to_semitones([220.0], 110.0) == [pytest.approx(12.0)]


def test_unvoiced_frames_excluded():
    times = [i * 0.01 for i in range(30)]
    f0 = [150.0 if i % 3 else 0.0 for i in range(30)]
    _, f = voiced_only(times, f0)
    assert len(f) == 20 and all(x > 0 for x in f)
    tr = track_from_f0(times, f0)
    assert len(tr.times) == 20 and all(math.isfinite(x) for x in tr.semitones)
    with pytest.raises(ValueError):
        track_from_f0([0.0, 0.01], [0.0, 120.0])


def test_events_m2_e2_with_timeline_and_summary():
    times = [i * 0.01 for i in range(3000)]
    f0 = [100.0 + 20.0 * math.sin(i / 50) for i in range(3000)]
    tr = track_from_f0(times, f0, CFG["S4"]["pitch_floor_hz"], CFG["S4"]["pitch_ceiling_hz"])
    ev = pitch_events(tr, 30.0, CFG, HASH)
    assert ev[-1].value["kind"] == "summary" and ev[-1].value["reference"] == "speaker_median"
    assert any(e.value["kind"] == "window" for e in ev)
    for e in ev:
        assert e.metric == "S4" and e.measurement_status == "M2" and e.evidence_tier == "E2"
        assert e.caveat_key in CFG["caveats"] and e.config_hash == HASH


def test_no_gendered_or_demographic_norms_in_module():
    import coach.analyzers.pitch as mod

    src = Path(mod.__file__).read_text(encoding="utf-8").lower()
    for word in ("male", "female", "gender", "demographic", "age_group"):
        assert word not in src.replace("no norms", "")


def _sine(freq, secs=2.0, sr=16000):
    return [0.5 * math.sin(2 * math.pi * freq * i / sr) for i in range(int(secs * sr))]


def test_praat_sine_fixture_is_flat_around_median():
    pytest.importorskip("parselmouth", reason="praat-parselmouth not installed")
    pytest.importorskip("numpy", reason="numpy not installed")
    tr = ParselmouthProsody(CFG).analyze(AudioClip(tuple(_sine(150.0)), 16000))
    assert len(tr.times) > 100
    assert max(abs(x) for x in tr.semitones) < 0.5


def test_praat_silence_has_no_voiced_frames():
    pytest.importorskip("parselmouth", reason="praat-parselmouth not installed")
    pytest.importorskip("numpy", reason="numpy not installed")
    with pytest.raises(ValueError):
        ParselmouthProsody(CFG).analyze(AudioClip((0.0,) * 16000, 16000))
