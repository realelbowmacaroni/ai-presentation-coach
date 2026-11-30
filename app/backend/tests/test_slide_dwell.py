import pytest

from coach.analyzers.slide_dwell import clean_times, dwell_events
from coach.config import load_config
from coach.schemas import Event

CFG, HASH = load_config()


def windows(ev):
    return [e for e in ev if e.value["kind"] == "window"]


def test_basic_dwell_and_ratio_to_median():
    ev = dwell_events([0, 10, 30, 60], 100, CFG, HASH)
    w = windows(ev)
    assert [e.value["dwell_s"] for e in w] == [10, 20, 30, 40]
    assert [e.value["ratio_to_median"] for e in w] == [0.4, 0.8, 1.2, 1.6]  # median 25
    assert ev[-1].value["kind"] == "summary" and len(ev) == 5
    assert ev[-1].value["median_dwell_s"] == 25.0
    assert ev[-1].value["longest_slide"] == 4 and ev[-1].value["shortest_slide"] == 1
    for e in ev:
        assert isinstance(e, Event)
        assert e.metric == "D3" and e.measurement_status == "M2" and e.evidence_tier == "E4"
        assert e.caveat_key == "slide_dwell"


def test_unsorted_and_duplicate_times():
    ev = dwell_events([30, 0, 10, 10, 10.01, 60], 100, CFG, HASH)
    assert [e.value["dwell_s"] for e in windows(ev)] == [10, 20, 30, 40]
    assert clean_times([5, 5, 1], 10) == [1.0, 5.0]


def test_last_slide_runs_to_end_of_talk():
    ev = dwell_events([0, 40], 100, CFG, HASH)
    last = windows(ev)[-1]
    assert last.t_start == 40 and last.t_end == 100 and last.value["dwell_s"] == 60


def test_times_outside_talk_ignored():
    ev = dwell_events([-5, 0, 50, 120], 100, CFG, HASH)
    assert [e.value["slide"] for e in windows(ev)] == [1, 2]


def test_single_slide_and_empty():
    ev = dwell_events([0], 30, CFG, HASH)
    assert windows(ev)[0].value["ratio_to_median"] == 1.0
    assert dwell_events([], 30, CFG, HASH) == []
    assert dwell_events([0, 5], 0, CFG, HASH) == []


def test_first_slide_not_at_zero_starts_at_first_change():
    w = windows(dwell_events([8, 20], 40, CFG, HASH))
    assert w[0].t_start == 8 and w[0].value["dwell_s"] == 12


def test_no_bands_or_targets():
    text = " ".join(str(e.value) for e in dwell_events([0, 10, 90], 100, CFG, HASH)).lower()
    for word in ("good", "bad", "poor", "aim", "too long", "too short"):
        assert word not in text
    assert pytest.approx(1.0) == windows(dwell_events([0, 10, 20], 30, CFG, HASH))[0].value[
        "ratio_to_median"
    ]
