import importlib.util
import os
import sys
import types

import pytest

from coach.analyzers import asr_local
from coach.analyzers.asr_local import (
    ApproxWord,
    LocalVerbatimASR,
    ModelNotInstalledError,
    StockWhisperRejected,
    check_verbatim_engine,
    chunk_bounds,
    decode_words,
    pick_filler_words,
)
from coach.analyzers.fillers import detect_fillers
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


def test_pick_filler_words_keeps_approx_flag():
    words = [ApproxWord("[UM]", 5.0, 5.0), Word("uh", 6.0, 6.2)]
    um, uh = pick_filler_words(words, ["um", "uh"])
    assert um.text == "um" and um.approx_time is True
    assert not getattr(uh, "approx_time", False)


def test_zero_fillers_pass_keeps_empty_list_and_split_engine_name():
    main = [Word("um", 0.0, 0.4), Word("hello", 1.0, 1.4)]
    a = LocalVerbatimASR(CFG, main_backend=lambda x: main, filler_backend=lambda x, m: [])
    t = a.transcribe(CLIP)
    assert t.filler_words == () and t.verbatim
    r = detect_fillers(t, 10.0, CFG, "h")
    assert r.blocked_metrics == () and r.events[-1].value["count"] == 0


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


# ---------------------------------------------------------------- local model loading


class _Stop(Exception):
    pass


@pytest.fixture
def models_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("COACH_MODELS_DIR", str(tmp_path))
    asr_local.clear_model_cache()
    yield tmp_path
    asr_local.clear_model_cache()


def _install_fw(root):
    d = root / "faster-whisper-large-v3-turbo"
    d.mkdir()
    (d / "model.bin").write_bytes(b"x")
    return d


def _install_crisper(root):
    d = root / "CrisperWhisper"
    d.mkdir()
    (d / "model.safetensors").write_bytes(b"x")
    (d / "tokenizer_config.json").write_text("{}", encoding="utf-8")
    return d


def _fake_fw(monkeypatch, calls):
    class FakeModel:
        def __init__(self, path, **kw):
            calls.append((path, kw))

        def transcribe(self, *a, **kw):
            return iter(()), None

    mod = types.ModuleType("faster_whisper")
    mod.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", mod)
    np = types.ModuleType("numpy")
    np.asarray = lambda x, dtype=None: x
    monkeypatch.setitem(sys.modules, "numpy", np)


def test_faster_whisper_loads_local_path_only_and_caches(models_dir, monkeypatch):
    folder = _install_fw(models_dir)
    calls = []
    _fake_fw(monkeypatch, calls)
    cfg = {"model": "large-v3-turbo", "device": "cpu"}
    asr_local.faster_whisper_words(CLIP, cfg)
    asr_local.faster_whisper_words(CLIP, cfg)
    assert len(calls) == 1  # cached across clips
    path, kw = calls[0]
    assert path == str(folder)
    assert kw["local_files_only"] is True


def test_faster_whisper_missing_model_error_has_no_path(models_dir, monkeypatch):
    _fake_fw(monkeypatch, [])
    with pytest.raises(ModelNotInstalledError) as ei:
        asr_local.faster_whisper_words(CLIP, {"model": "large-v3-turbo", "device": "cpu"})
    msg = str(ei.value)
    assert "installer" in msg
    assert str(models_dir) not in msg
    assert "\\" not in msg and "/" not in msg


def _fake_hf(monkeypatch, calls):
    class FakeProc:
        tokenizer = None

        @classmethod
        def from_pretrained(cls, path, **kw):
            calls.append(("proc", path, kw))
            return lambda *a, **k: (_ for _ in ()).throw(_Stop())

    class FakeModel:
        @classmethod
        def from_pretrained(cls, path, **kw):
            calls.append(("model", path, kw))
            return cls()

        def to(self, dev):
            return self

    tr = types.ModuleType("transformers")
    tr.WhisperProcessor = FakeProc
    tr.WhisperForConditionalGeneration = FakeModel
    monkeypatch.setitem(sys.modules, "transformers", tr)
    torch = types.ModuleType("torch")
    torch.cuda = types.SimpleNamespace(is_available=lambda: False, empty_cache=lambda: None)
    torch.float16 = torch.float32 = "f"
    monkeypatch.setitem(sys.modules, "torch", torch)
    np = types.ModuleType("numpy")
    np.asarray = lambda x, dtype=None: [0.0] * 16000
    monkeypatch.setitem(sys.modules, "numpy", np)


def test_crisper_loads_local_path_only_and_caches(models_dir, monkeypatch):
    folder = _install_crisper(models_dir)
    calls = []
    _fake_hf(monkeypatch, calls)
    for _ in range(2):
        with pytest.raises(_Stop):
            asr_local.crisper_words(CLIP, "nyrahealth/CrisperWhisper", [])
    assert [c[0] for c in calls] == ["proc", "model"]  # loaded once for two calls
    for _, path, kw in calls:
        assert path == str(folder)
        assert kw["local_files_only"] is True


def test_crisper_missing_model_error_has_no_path(models_dir, monkeypatch):
    _fake_hf(monkeypatch, [])
    with pytest.raises(ModelNotInstalledError) as ei:
        asr_local.crisper_words(CLIP, "nyrahealth/CrisperWhisper", [])
    msg = str(ei.value)
    assert "installer" in msg
    assert str(models_dir) not in msg


def _clip():
    return AudioClip(samples=[0.0] * 16000, sample_rate=16000)


def test_gpu_out_of_memory_retries_slot_ab_on_the_cpu(monkeypatch):
    calls = []
    cleared = []
    monkeypatch.setattr(asr_local, "clear_model_cache", lambda: cleared.append(True))

    def main(audio):
        calls.append(asr_local._FORCE_CPU)
        if len(calls) == 1:
            raise RuntimeError("CUDA out of memory. Tried to allocate 20.00 MiB.")
        return [Word("hello", 0.0, 0.5)]

    a = LocalVerbatimASR(CFG, main_backend=main, filler_backend=lambda x, m: [])
    tr = a.transcribe(_clip())
    assert calls == [False, True]  # first on the GPU, then again with the CPU forced
    assert cleared == [True]
    assert [w.text for w in tr.words] == ["hello"]
    assert asr_local._FORCE_CPU is False  # the fallback does not leak into the next run


def test_other_errors_are_not_retried():
    def main(audio):
        raise RuntimeError("model file is corrupt")

    a = LocalVerbatimASR(CFG, main_backend=main, filler_backend=lambda x, m: [])
    with pytest.raises(RuntimeError, match="corrupt"):
        a.transcribe(_clip())


def test_out_of_memory_on_the_cpu_too_is_raised(monkeypatch):
    monkeypatch.setattr(asr_local, "clear_model_cache", lambda: None)

    def main(audio):
        raise MemoryError("out of memory")

    a = LocalVerbatimASR(CFG, main_backend=main, filler_backend=lambda x, m: [])
    with pytest.raises(MemoryError):
        a.transcribe(_clip())


def test_forced_cpu_overrides_auto_and_cuda_devices(monkeypatch):
    monkeypatch.setattr(asr_local, "_FORCE_CPU", True)
    assert asr_local._device({"device": "auto"}) == ("cpu", "int8")
    assert asr_local._device({"device": "cuda"}) == ("cpu", "int8")
    assert asr_local._cuda_ok() is False


@pytest.mark.parametrize(
    "exc",
    [RuntimeError("CUDA out of memory."), RuntimeError("CUDA failed with error out of memory")],
)
def test_is_gpu_oom_matches_torch_and_ctranslate2_messages(exc):
    assert asr_local.is_gpu_oom(exc)
    assert not asr_local.is_gpu_oom(RuntimeError("Library cublas64_12.dll is not found"))
