import ast
from pathlib import Path

import pytest

from coach import slots
from coach.slots import (
    ClipRef,
    LLMRequest,
    Slot0Demuxer,
    SlotABTranscriber,
    SlotCProsody,
    SlotDPose,
    SlotE1Slides,
    SlotE2Sync,
    SlotFClassifier,
    SlotGLLM,
)
from coach.testing import fakes

PAIRS = [
    (fakes.FakeDemuxer, Slot0Demuxer),
    (fakes.FakeTranscriber, SlotABTranscriber),
    (fakes.FakeProsody, SlotCProsody),
    (fakes.FakePose, SlotDPose),
    (fakes.FakeSlides, SlotE1Slides),
    (fakes.FakeSync, SlotE2Sync),
    (fakes.FakeClassifier, SlotFClassifier),
    (fakes.FakeLLM, SlotGLLM),
]


@pytest.mark.parametrize(("fake", "proto"), PAIRS)
def test_fakes_satisfy_protocols(fake, proto):
    assert isinstance(fake(), proto)


def test_fakes_are_deterministic_and_chain():
    d = fakes.FakeDemuxer().demux("x")
    assert fakes.FakeDemuxer().demux("x") == d
    tr = fakes.FakeTranscriber().transcribe(d.audio)
    assert tr == fakes.FakeTranscriber().transcribe(d.audio)
    assert tr.verbatim and tr.filler_words
    assert fakes.FakeProsody().analyze(d.audio).semitones
    assert fakes.FakePose().track(d.frames).framing_ok
    deck = fakes.FakeSlides().analyze("deck.pdf")
    assert fakes.FakeSync().sync(deck, tr).spans
    assert fakes.FakeClassifier().classify((ClipRef(0.0, 10.0),))[0].label
    res = fakes.FakeLLM().run(LLMRequest(transcript=tr.text, metrics={}))
    assert res.payload["ai_tag"] == "AI-written, unvalidated"


def test_slots_have_no_vendor_imports():
    allowed = {"__future__", "dataclasses", "typing"}
    tree = ast.parse(Path(slots.__file__).read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert roots <= allowed, roots - allowed


def test_draft_criteria_contract_and_fake():
    from coach.slots import CriteriaDraft, CriteriaDraftRequest

    req = CriteriaDraftRequest(goal="Open with a question. Close with a summary. Third.", max_items=1, max_chars_per_item=50)
    draft = fakes.FakeLLM().draft_criteria(req)
    assert isinstance(draft, CriteriaDraft)
    assert len(draft.criteria) == 1 and all(len(c) <= 50 for c in draft.criteria)
    assert draft == fakes.FakeLLM().draft_criteria(req)
    assert isinstance(fakes.FakeLLM(), SlotGLLM)
    with pytest.raises(AttributeError):
        req.goal = "x"  # frozen
