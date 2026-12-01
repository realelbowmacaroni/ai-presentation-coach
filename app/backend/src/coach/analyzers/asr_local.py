"""Slot A+B: local verbatim ASR adapter.

Two passes over the same audio, both local:

* faster-whisper (``asr.model``, large-v3-turbo) gives word timestamps for S1 and S2.
* CrisperWhisper (``fillers.engine``) keeps the um/uh tokens that stock Whisper drops, and
  gives the verbatim filler words for S3. The ``[UM]``/``[UH]`` token ids are mapped directly
  because the stock decode pipeline cannot render them. The encoder runs separately and audio
  is cut into chunks of at most 30 s at pauses.

Guard: stock or prompted Whisper is never accepted for the filler engine (measurement status
M3, never shown). All heavy imports are lazy, so this module loads without ML packages; weights
come from the first-run downloader, not the repo. Audio is passed to faster-whisper as a numpy
array rather than a path (faster-whisper 1.2.1 breaks with av 19 when decoding a file).
"""

from __future__ import annotations

import contextlib
import gc
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from coach.slots import AudioClip, Transcript, Word

MEASUREMENT_STATUS = "M2"
VERBATIM_ENGINE_MARKER = "crisperwhisper"
SPECIAL_TOKEN_FLOOR = 50257  # ids at or above this are special/timestamp tokens
WORD_SEPARATOR_TOKEN = 220
REQUIRED_SAMPLE_RATE = 16000

# Folder names the model installer (#86) writes under the models folder (``target`` in
# ``app/config/models.yaml``), and the file that proves the weights are there.
FASTER_WHISPER_DIR_PREFIX = "faster-whisper-"
FASTER_WHISPER_WEIGHTS = "model.bin"
CRISPER_DIR = "CrisperWhisper"
CRISPER_WEIGHTS = "model.safetensors"

_MODEL_CACHE: dict[tuple[Any, ...], Any] = {}
# Set while Slot A+B re-runs on the CPU after the GPU ran out of memory (see transcribe()).
_FORCE_CPU = False

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ApproxWord(Word):
    """A word whose time is only the start of its audio chunk (timed decode failed)."""

    approx_time: bool = True


MainBackend = Callable[[AudioClip], list[Word]]
FillerBackend = Callable[[AudioClip, Sequence[Word]], list[Word]]


class StockWhisperRejected(ValueError):
    """Stock or prompted Whisper was configured for the verbatim slot (M3, refused)."""


def check_verbatim_engine(engine: str | None, initial_prompt: str | None = None) -> str:
    """Refuse anything that is not a verbatim model; return the accepted engine id."""
    if initial_prompt:
        raise StockWhisperRejected("prompted Whisper is not allowed for fillers (M3)")
    if not engine or VERBATIM_ENGINE_MARKER not in engine.lower():
        raise StockWhisperRejected(
            "fillers need a verbatim engine (CrisperWhisper); stock Whisper is M3 and refused"
        )
    return engine


def norm(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def chunk_bounds(
    n_samples: int,
    sample_rate: int,
    main_words: Sequence[Word] = (),
    max_s: float = 30.0,
    min_s: float = 18.0,
) -> list[tuple[float, float]]:
    """Cut points at most ``max_s`` apart, preferring the longest word gap in each window."""
    total = n_samples / sample_rate
    gaps = [((a.t1 + b.t0) / 2, b.t0 - a.t1) for a, b in pairwise(main_words)]
    out: list[tuple[float, float]] = []
    start = 0.0
    while total - start > max_s:
        cand = [g for g in gaps if start + min_s <= g[0] <= start + max_s - 0.5]
        cut = max(cand, key=lambda g: g[1])[0] if cand else start + max_s
        out.append((start, cut))
        start = cut
    out.append((start, total))
    return out


def decode_words(
    ids: Sequence[int], times: Sequence[float], tokenizer: Any, filler_ids: dict[int, str]
) -> list[tuple[str, float, float]]:
    """Group token ids into words (separated by token 220) with start and end times.

    A lone filler token is emitted as its ``[UM]``/``[UH]`` label.
    """
    words: list[tuple[str, float, float]] = []
    cur: list[int] = []
    cur_t: float | None = None

    def flush(t_end: float) -> None:
        nonlocal cur, cur_t
        if cur and cur_t is not None:
            if len(cur) == 1 and cur[0] in filler_ids:
                w = filler_ids[cur[0]]
            else:
                w = tokenizer.decode(cur, skip_special_tokens=True).strip()
            if w:
                words.append((w, cur_t, t_end))
        cur, cur_t = [], None

    for i, t in zip(ids, times, strict=False):
        if i >= SPECIAL_TOKEN_FLOOR and i not in filler_ids:
            continue
        if i == WORD_SEPARATOR_TOKEN:
            flush(t)
            continue
        if not cur:
            cur_t = t
        cur.append(i)
    flush(times[-1] if times else 0.0)
    return words


def pick_filler_words(words: Sequence[Word], lexicon: Sequence[str]) -> list[Word]:
    lex = {x.lower() for x in lexicon}
    return [replace(w, text=norm(w.text)) for w in words if norm(w.text) in lex]


def _free() -> None:
    gc.collect()
    with contextlib.suppress(Exception):  # torch is optional
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def _cuda_ok() -> bool:
    """True when a CUDA GPU can be used (and no CPU fallback is in force)."""
    if _FORCE_CPU:
        return False
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:  # noqa: BLE001
        return False


def is_gpu_oom(exc: BaseException) -> bool:
    """A CUDA out-of-memory error from torch or ctranslate2 (both say "out of memory")."""
    return type(exc).__name__ == "OutOfMemoryError" or "out of memory" in str(exc).lower()


@contextlib.contextmanager
def _cpu_only():
    global _FORCE_CPU
    previous, _FORCE_CPU = _FORCE_CPU, True
    try:
        yield
    finally:
        _FORCE_CPU = previous


def _device(asr_cfg: dict[str, Any]) -> tuple[str, str]:
    dev = asr_cfg.get("device", "auto")
    if dev == "auto" or (dev == "cuda" and _FORCE_CPU):
        dev = "cuda" if _cuda_ok() else "cpu"
    ct = asr_cfg.get("compute_type", "auto")
    if ct == "auto":
        ct = "float16" if dev == "cuda" else "int8"
    return dev, ct


def _as_array(audio: AudioClip) -> Any:
    import numpy as np

    if audio.sample_rate != REQUIRED_SAMPLE_RATE:
        raise ValueError("ASR expects 16 kHz mono audio from Slot 0")
    return np.asarray(audio.samples, dtype="float32")


class ModelNotInstalledError(FileNotFoundError):
    """A required ASR model is not in the models folder (message carries no local path)."""


def local_model_dir(subfolder: str, weights_file: str, label: str) -> Path:
    """Installed model folder under the models dir, or a clear installer-step error."""
    from coach.models.download import resolve_models_dir

    folder = resolve_models_dir() / subfolder
    if not (folder / weights_file).is_file():
        raise ModelNotInstalledError(
            f"The {label} speech model is not installed. Run the model installer "
            "(first-run model download) to install it, then try again."
        )
    return folder


def _cached(key: tuple[Any, ...], load: Callable[[], Any]) -> Any:
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = load()
    return _MODEL_CACHE[key]


def clear_model_cache() -> None:
    """Drop cached models (frees memory; used by tests)."""
    _MODEL_CACHE.clear()
    _free()


def faster_whisper_words(audio: AudioClip, asr_cfg: dict[str, Any]) -> list[Word]:
    """Word timestamps from faster-whisper (numpy-array input, not a path)."""
    from faster_whisper import WhisperModel

    dev, ct = _device(asr_cfg)
    name = asr_cfg.get("model", "large-v3-turbo")
    path = str(
        local_model_dir(FASTER_WHISPER_DIR_PREFIX + name, FASTER_WHISPER_WEIGHTS, "faster-whisper")
    )

    def load(device: str, compute_type: str) -> Any:
        return _cached(
            ("fw", path, device, compute_type),
            lambda: WhisperModel(
                path, device=device, compute_type=compute_type, local_files_only=True
            ),
        )

    try:
        model = load(dev, ct)
    except Exception:
        if dev == "cpu":
            raise
        model = load("cpu", "int8")
    try:
        segs, _ = model.transcribe(
            _as_array(audio),
            language=asr_cfg.get("language", "en"),
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        words = []
        for s in segs:
            for w in s.words or []:
                txt = w.word.strip()
                if txt:
                    words.append(Word(txt, round(float(w.start), 3), round(float(w.end), 3)))
    finally:
        _free()
    return words


def crisper_words(audio: AudioClip, model_id: str, main_words: Sequence[Word]) -> list[Word]:
    """All verbatim words from CrisperWhisper, with the um/uh tokens kept."""
    import json

    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    # model_id names the engine (guarded for M3); weights always come from the installed folder.
    folder = local_model_dir(CRISPER_DIR, CRISPER_WEIGHTS, "CrisperWhisper")
    path = str(folder)
    dev = "cuda" if _cuda_ok() else "cpu"
    dtype = torch.float16 if dev == "cuda" else torch.float32
    proc = _cached(
        ("cw-proc", path),
        lambda: WhisperProcessor.from_pretrained(path, local_files_only=True),
    )
    model = _cached(
        ("cw-model", path, dev),
        lambda: WhisperForConditionalGeneration.from_pretrained(
            path, dtype=dtype, local_files_only=True
        ).to(dev),
    )
    try:
        with open(folder / "tokenizer_config.json", encoding="utf-8") as fh:
            tok_cfg = json.load(fh)
        filler_ids = {
            int(k): v["content"]
            for k, v in tok_cfg.get("added_tokens_decoder", {}).items()
            if v["content"] in ("[UM]", "[UH]")
        }
        arr = _as_array(audio)
        sr = audio.sample_rate
        out_words: list[Word] = []
        for c0, c1 in chunk_bounds(len(arr), sr, main_words):
            seg = arr[int(c0 * sr) : int(c1 * sr)]
            feats = proc(seg, sampling_rate=sr, return_tensors="pt").input_features.to(dev, dtype)
            gen_kwargs = {"language": "en", "task": "transcribe", "num_beams": 1}
            stamped = True
            try:
                with torch.no_grad():  # encoder run separately: avoids OOM on 8 GB cards
                    enc = model.model.encoder(feats)
                out = model.generate(
                    encoder_outputs=enc,
                    return_token_timestamps=True,
                    return_dict_in_generate=True,
                    **gen_kwargs,
                )
                ids = out["sequences"][0].tolist()
                ts = out["token_timestamps"][0].tolist()
            except Exception:  # noqa: BLE001 - fall back to untimed decode
                stamped = False
                if dev == "cuda":
                    torch.cuda.empty_cache()
                ids = model.generate(feats, **gen_kwargs)[0].tolist()
                ts = [0.0] * len(ids)
            for w, t0, t1 in decode_words(ids, ts, proc.tokenizer, filler_ids):
                if stamped:
                    out_words.append(Word(w, round(c0 + t0, 3), round(c0 + t1, 3)))
                else:
                    out_words.append(ApproxWord(w, round(c0, 3), round(c0, 3)))
    finally:
        _free()
    return out_words


class LocalVerbatimASR:
    """Slot A+B adapter (satisfies ``coach.slots.SlotABTranscriber``).

    ``main_backend`` and ``filler_backend`` default to the real models and can be replaced
    with fakes in tests.
    """

    measurement_status = MEASUREMENT_STATUS

    def __init__(
        self,
        cfg: dict[str, Any],
        main_backend: MainBackend | None = None,
        filler_backend: FillerBackend | None = None,
        initial_prompt: str | None = None,
    ) -> None:
        fcfg = cfg["fillers"]
        self.filler_engine = check_verbatim_engine(fcfg.get("engine"), initial_prompt)
        self.lexicon = tuple(fcfg.get("lexicon", ()))
        self.asr_cfg = dict(cfg.get("asr", {}))
        self.main_backend = main_backend or (lambda a: faster_whisper_words(a, self.asr_cfg))
        self.filler_backend = filler_backend or (
            lambda a, mw: crisper_words(a, self.filler_engine, mw)
        )

    @property
    def engine_name(self) -> str:
        return f"{self.filler_engine} (verbatim) + faster-whisper {self.asr_cfg.get('model', '')}"

    def transcribe(self, audio: AudioClip) -> Transcript:
        try:
            return self._transcribe(audio)
        except Exception as exc:
            if not is_gpu_oom(exc) or _FORCE_CPU:
                raise
            # The GPU ran out of memory (an 8 GB card shared with other apps can). Drop the GPU
            # models and run this step on the CPU: slower, but S1/S2/S3 still get measured.
            log.warning("Slot A+B: GPU out of memory, retrying on the CPU")
            clear_model_cache()
            with _cpu_only():
                return self._transcribe(audio)

    def _transcribe(self, audio: AudioClip) -> Transcript:
        main = self.main_backend(audio)
        verbatim = self.filler_backend(audio, main)
        # ``verbatim`` describes the filler source (the CrisperWhisper pass, which ran). The
        # ``words`` are stock faster-whisper output; the split engine name tells the S3
        # analyzer not to scan them, so an empty filler list means "zero fillers found".
        return Transcript(
            engine=self.engine_name,
            verbatim=verbatim is not None,
            words=tuple(main),
            filler_words=tuple(pick_filler_words(verbatim, self.lexicon)),
        )
