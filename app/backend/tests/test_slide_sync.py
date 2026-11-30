from pathlib import Path

import pytest

from coach.analyzers.slide_sync import EXCLUSION_KEY, AutoTimeSync
from coach.analyzers.slides_pdf import TypedTimeSync
from coach.config import load_config
from coach.slots import SlideDeck, SlideMetric, SlotE2Sync, Transcript, Word

CFG, _ = load_config()
SYNC = {"window_s": 4.0, "min_confidence": 0.05, "switch_penalty": 0.3, "skip_penalty": 0.2}
CFG = {**CFG, "slide_sync": SYNC}

TOPICS = [
    "solar panels photovoltaic cells efficiency sunlight",
    "battery storage lithium capacity discharge grid",
    "wind turbines blades offshore generators coastline",
]
FILLER = ["and", "so", "we", "see", "how", "it", "works", "here"]


def deck(texts=TOPICS):
    return SlideDeck(
        slides=tuple(SlideMetric(i + 1, t, len(t.split())) for i, t in enumerate(texts))
    )


def talk(segments, step=0.5):
    """segments: [(start, end, vocab)]; vocab words repeat to fill the interval."""
    out = []
    for t0, t1, vocab in segments:
        t, i = t0, 0
        while t < t1:
            out.append(Word(vocab[i % len(vocab)], t, t + 0.4))
            t += step
            i += 1
    return Transcript("fake", True, tuple(out))


def vocab(i):
    return TOPICS[i].split() + FILLER


def test_satisfies_protocol():
    assert isinstance(AutoTimeSync(CFG), SlotE2Sync)


def test_estimates_changes_within_tolerance():
    ats = AutoTimeSync(CFG)
    sync = ats.sync(deck(), talk([(0, 20, vocab(0)), (20, 45, vocab(1)), (45, 70, vocab(2))]))
    assert ats.last_result.mode == "auto"
    assert [s.index for s in sync.spans] == [1, 2, 3]
    assert sync.spans[0].t_start == 0.0
    assert sync.spans[1].t_start == pytest.approx(20, abs=SYNC["window_s"])
    assert sync.spans[2].t_start == pytest.approx(45, abs=SYNC["window_s"])
    assert all(s.reading_overlap is not None for s in sync.spans)
    assert ats.last_result.confidence >= SYNC["min_confidence"]


def test_skipped_slide_forward_only():
    ats = AutoTimeSync(CFG)
    sync = ats.sync(deck(), talk([(0, 20, vocab(0)), (20, 45, vocab(2))]))
    assert [s.index for s in sync.spans] == [1, 3]


def test_never_goes_backward():
    ats = AutoTimeSync(CFG)
    sync = ats.sync(deck(), talk([(0, 20, vocab(1)), (20, 40, vocab(0))]))
    idx = [s.index for s in sync.spans]
    assert idx == sorted(idx)


def test_low_confidence_skips_with_exclusion():
    ats = AutoTimeSync(CFG)
    sync = ats.sync(
        deck(), talk([(0, 60, ["well", "thing", "people", "know", "think", "okay", "yeah"])])
    )
    assert sync.spans == ()
    assert ats.last_result.mode == "skipped"
    assert ats.last_result.exclusion_key == EXCLUSION_KEY


def test_threshold_from_config_controls_skip():
    strict = {**CFG, "slide_sync": {**SYNC, "min_confidence": 5.0}}
    ats = AutoTimeSync(strict)
    tr = talk([(0, 20, vocab(0)), (20, 45, vocab(1)), (45, 70, vocab(2))])
    assert ats.sync(deck(), tr).spans == ()


def test_empty_inputs_skip():
    ats = AutoTimeSync(CFG)
    assert ats.sync(deck(), Transcript("f", True, ())).spans == ()
    assert ats.sync(deck(TOPICS[:1]), talk([(0, 20, vocab(0))])).spans == ()


def test_typed_times_win():
    tr = talk([(0, 20, vocab(0)), (20, 45, vocab(1)), (45, 70, vocab(2))])
    auto = AutoTimeSync(CFG).for_run([0.0, 10.0, 30.0], 70.0)
    typed = TypedTimeSync([0.0, 10.0, 30.0], 70.0, CFG)
    assert auto.sync(deck(), tr) == typed.sync(deck(), tr)
    assert auto.last_result.mode == "typed"


def test_drift_is_internal_only():
    ats = AutoTimeSync(CFG)
    sync = ats.sync(deck(), talk([(0, 20, vocab(0)), (20, 45, vocab(1)), (45, 70, vocab(2))]))
    assert ats.last_result.drift
    assert not hasattr(sync, "drift") and "drift" not in repr(sync)


@pytest.mark.slow
def test_real_transcript_alignment():
    """Needs a word-timestamp JSON ([{w,t0,t1}]), a deck PDF and truth times via env vars."""
    import json
    import os

    pytest.importorskip("pymupdf")
    tx, pdf, truth = (os.environ.get(k) for k in ("SYNC_TRANSCRIPT", "SYNC_PDF", "SYNC_TRUTH"))
    if not (tx and pdf and truth):
        pytest.skip("SYNC_TRANSCRIPT, SYNC_PDF and SYNC_TRUTH not set")
    from coach.analyzers.slides_pdf import PdfSlides

    words = tuple(Word(w["w"], w["t0"], w["t1"]) for w in json.loads(Path(tx).read_text()))
    ats = AutoTimeSync(CFG)
    ats.sync(PdfSlides().analyze(pdf), Transcript("real", False, words))
    expected = [float(t) for t in truth.split(",")]
    assert len(ats.last_result.change_times) == len(expected)
    for got, want in zip(ats.last_result.change_times, expected, strict=True):
        assert abs(got - want) <= 2 * SYNC["window_s"]
