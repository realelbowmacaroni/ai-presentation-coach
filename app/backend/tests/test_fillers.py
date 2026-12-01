import pytest

from coach.analyzers.asr_local import ApproxWord
from coach.analyzers.fillers import detect_fillers, is_verbatim_source
from coach.config import load_config
from coach.gating.firewall import project_for_ui
from coach.gating.manifest import build_manifest
from coach.schemas import SessionRecord
from coach.slots import Transcript, Word

CFG, HASH = load_config()
VERBATIM = "nyrahealth/CrisperWhisper (verbatim) + faster-whisper large-v3-turbo"
SINGLE = "nyrahealth/CrisperWhisper (verbatim)"


def _fixture(engine=VERBATIM, verbatim=True):
    words = tuple(
        Word(t, i * 0.5, i * 0.5 + 0.3) for i, t in enumerate(["so", "um", "we", "uh", "go"])
    )
    return Transcript(engine=engine, verbatim=verbatim, words=words)


def test_detects_um_uh_in_verbatim_fixture():
    r = detect_fillers(_fixture(engine=SINGLE), 10.0, CFG, HASH)
    fillers = [e for e in r.events if e.value["kind"] == "filler"]
    assert [e.value["word"] for e in fillers] == ["um", "uh"]
    assert (fillers[0].t_start, fillers[0].t_end) == (0.5, 0.8)
    summary = r.events[-1].value
    assert summary["count"] == 2 and summary["by_word"] == {"um": 1, "uh": 1}
    assert summary["per_min"] == 12.0
    assert r.blocked_metrics == ()


def test_uses_dedicated_filler_words_when_present():
    t = Transcript(
        engine=VERBATIM,
        verbatim=True,
        words=(Word("hello", 0, 1),),
        filler_words=(Word("um", 1.0, 1.2), Word("[UH]", 2.0, 2.2)),
    )
    r = detect_fillers(t, 5.0, CFG, HASH)
    assert r.events[-1].value["count"] == 2


@pytest.mark.parametrize(
    "engine,verbatim",
    [
        ("faster-whisper large-v3-turbo", False),
        ("openai/whisper-large-v3 (stock)", True),
        ("faster-whisper (prompted)", True),
        ("nyrahealth/CrisperWhisper prompted", True),
        ("nyrahealth/CrisperWhisper", False),
    ],
)
def test_stock_whisper_source_is_m3_and_emits_no_events(engine, verbatim):
    t = _fixture(engine=engine, verbatim=verbatim)
    assert not is_verbatim_source(t)
    r = detect_fillers(t, 10.0, CFG, HASH)
    assert r.events == ()
    assert r.blocked_metrics == ("S3",) and r.block_reason


def test_blocked_s3_never_reaches_ui_and_manifest_explains():
    r = detect_fillers(_fixture(engine="faster-whisper (prompted)"), 10.0, CFG, HASH)
    manifest = build_manifest(CFG, s3_available=False, blocked_metrics=r.blocked_metrics)
    assert manifest and any("S3" in line or "iller" in line for line in manifest)
    record = SessionRecord(
        session_id="s",
        pipeline_version=CFG["pipeline_version"],
        config_hash=HASH,
        talk_type="voice_only",
        context="Other",
        events=list(r.events),
    )
    payload = project_for_ui(record, manifest)
    assert not any(e.metric == "S3" for e in payload.events)
    assert payload.what_we_did_not_assess == manifest


def test_events_tagged_m2():
    r = detect_fillers(_fixture(engine=SINGLE), 10.0, CFG, HASH)
    assert r.events
    for e in r.events:
        assert e.measurement_status == "M2" and e.metric == "S3"
        assert e.display == "experimental" and e.evidence_tier == "E4"
        assert e.caveat_key in CFG["caveats"]
        assert e.config_hash == HASH and not e.v1_passed


def test_zero_fillers_from_verbatim_pass_ignores_stock_words_with_um():
    t = _fixture(engine=VERBATIM)  # stock words contain "um"/"uh", filler_words is empty
    r = detect_fillers(t, 10.0, CFG, HASH)
    assert r.blocked_metrics == ()
    assert [e for e in r.events if e.value["kind"] == "filler"] == []
    assert r.events[-1].value["count"] == 0


def test_single_engine_verbatim_words_still_scanned_without_filler_list():
    r = detect_fillers(_fixture(engine=SINGLE), 10.0, CFG, HASH)
    assert r.events[-1].value["count"] == 2


def test_approximate_time_fillers_carry_flag_and_caveat_copy():
    t = Transcript(
        engine=VERBATIM,
        verbatim=True,
        words=(Word("hello", 0, 1),),
        filler_words=(ApproxWord("um", 5.0, 5.0), Word("uh", 7.0, 7.2)),
    )
    r = detect_fillers(t, 20.0, CFG, HASH)
    um, uh = [e for e in r.events if e.value["kind"] == "filler"]
    assert um.value["approx_time"] is True
    assert um.value["approx_time_caveat_key"] in CFG["caveats"]
    assert "approx_time" not in uh.value
    assert all(e.measurement_status == "M2" for e in r.events)
