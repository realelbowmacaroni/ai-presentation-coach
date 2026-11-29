import importlib.util
import os

import pytest

from coach.analyzers.asr_local import (
    LocalVerbatimASR,
    StockWhisperRejected,
    check_verbatim_engine,
    chunk_bounds,
    decode_words,
    pick_filler_words,
)
from coach.config import load_config
from coach.slots import AudioClip, SlotABTranscriber, Word

CFG, _ = load_config()
CLIP = AudioClip((0.0,) * 16000, 16000)


class _Tok:
    def decode(self, ids, skip_special_tokens=True):
        return "".join(chr(i) for i in ids)


def _fake_adapter(cfg=CFG):
    main = [Word("hello", 0.0, 0.4), Word("world", 1.0, 1.4)]
    verb = [
        Word("hello", 0.0, 0.4),
        Word("[UM]", 0.5, 0.8),
        Word("world", 1.0, 1.4),
        Word("[UH]", 1.5, 1.7),
    ]
    return LocalVerbatimASR(cfg, main_backend=lambda a: main, filler_backend=lambda a, m: verb)


def test_adapter_satisfies_slot_ab():
    a = _fake_adapter()
    assert isinstance(a, SlotABTranscriber)
    t = a.transcribe(CLIP)
    assert t.verbatim and [w.text for w in t.words] == ["hello", "world"]
    assert [(w.text, w.t0) for w in t.filler_words] == [("um", 0.5), ("uh", 1.5)]
    assert "crisperwhisper" in t.engine.lower()


def test_output_tagged_m2():
    a = _fake_adapter()
    assert a.measurement_status == "M2"


@pytest.mark.parametrize(
    "engine", ["openai/whisper-large-v3", "large-v3-turbo", "faster-whisper prompted", "", None]
)
def test_stock_whisper_config_rejected(engine):
    cfg = {**CFG, "fillers": {**CFG["fillers"], "engine": engine}}
    with pytest.raises(StockWhisperRejected):
        LocalVerbatimASR(cfg)


def test_prompted_whisper_rejected_even_with_verbatim_engine():
    with pytest.raises(StockWhisperRejected):
        LocalVerbatimASR(CFG, initial_prompt="Umm, let me think")
    assert check_verbatim_engine(CFG["fillers"]["engine"])


def test_decode_words_maps_filler_tokens():
    ids = [104, 105, 220, 60000, 220, 119, 50257]
    ts = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    out = decode_words(ids, ts, _Tok(), {60000: "[UM]"})
    assert [w for w, _, _ in out] == ["hi", "[UM]", "w"]
    assert out[1][1:] == (0.3, 0.4)


def test_chunk_bounds_cut_at_longest_gap():
    words = [Word("a", 0.0, 19.0), Word("b", 21.0, 22.0), Word("c", 22.1, 40.0)]
    bounds = chunk_bounds(45 * 16000, 16000, words)
    assert bounds[0] == (0.0, 20.0)
    assert bounds[-1][1] == 45.0 and all(b - a <= 30.0 for a, b in bounds)
    assert chunk_bounds(10 * 16000, 16000) == [(0.0, 10.0)]


def test_pick_filler_words_uses_lexicon():
    words = [Word("Um,", 0, 1), Word("hello", 1, 2), Word("[UH]", 2, 3)]
    assert [w.text for w in pick_filler_words(words, ["um", "uh"])] == ["um", "uh"]


_HEAVY = ("faster_whisper", "transformers", "torch", "numpy")


@pytest.mark.slow
def test_heavy_model_transcribes_sample_clip():
    media = os.environ.get("COACH_SAMPLE_MEDIA")
    if not media or not os.path.isfile(media):
        pytest.skip("set COACH_SAMPLE_MEDIA to a sample recording to run the real-model test")
    missing = [m for m in _HEAVY if importlib.util.find_spec(m) is None]
    if missing:
        pytest.skip(f"ASR extras not installed: {', '.join(missing)}")
    from coach.analyzers.slot0_media import FFmpegDemuxer

    with FFmpegDemuxer(require_video=False) as demuxer:
        audio = demuxer.demux(media).audio
    t = LocalVerbatimASR(CFG).transcribe(audio)
    print(f"words={len(t.words)} fillers={len(t.filler_words)}")
    assert t.words
    assert len(t.filler_words) == int(os.environ.get("COACH_SAMPLE_FILLERS", "8"))
