"""S3 filler detection from verbatim word timestamps, with the M3 hard-block guard.

Fillers are only counted when the transcript comes from a verbatim engine (CrisperWhisper).
Stock or prompted Whisper keeps only 2-10% of fillers, so for such a source this module emits
no events at all and reports ``S3`` in ``blocked_metrics`` (measurement status M3). The caller
passes that list to the firewall and manifest so the metric never reaches the UI and the
manifest says why. There is no fallback to a prompted model. The lexicon comes from config.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any

from coach.schemas import Event
from coach.slots import Transcript, Word

S3_CAVEAT = "filler_experimental"
VERBATIM_MARKER = "crisperwhisper"
BLOCKED_MARKERS = ("stock", "prompted")
# Engine names of the split adapter read "<verbatim model> (verbatim) + <stock model> ...": the
# filler list is verbatim but ``words`` come from a separate stock pass. Never scan those words.
SPLIT_ENGINE_SEPARATOR = " + "
APPROX_CAVEAT = "filler_approximate_time"


@dataclass(frozen=True)
class FillerResult:
    events: tuple[Event, ...]
    blocked_metrics: tuple[str, ...] = ()
    block_reason: str | None = None


def is_verbatim_source(transcript: Transcript) -> bool:
    """True only for a transcript flagged verbatim from a verbatim-capable engine."""
    engine = transcript.engine.lower()
    if not transcript.verbatim or VERBATIM_MARKER not in engine:
        return False
    return not any(m in engine for m in BLOCKED_MARKERS)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def words_are_verbatim(transcript: Transcript) -> bool:
    """True when ``words`` themselves come from the verbatim pass (single-engine source).

    A split engine (verbatim filler pass + stock word pass) returns False: its ``words`` are
    stock Whisper output, which keeps only 2-10% of fillers (M3) and must never be scanned.
    """
    return is_verbatim_source(transcript) and SPLIT_ENGINE_SEPARATOR not in transcript.engine


def find_fillers(transcript: Transcript, lexicon: list[str]) -> list[Word]:
    """Filler words from the verbatim filler list.

    A non-empty ``filler_words`` is used as is. When it is empty, the verbatim pass found zero
    fillers or no separate pass exists; ``words`` are scanned only in the second case and only
    if they are verbatim themselves (``words_are_verbatim``). Stock words are never scanned.
    """
    lex = {x.lower() for x in lexicon}
    source = transcript.filler_words
    if not source and words_are_verbatim(transcript):
        source = transcript.words
    return [replace(w, text=_norm(w.text)) for w in source if _norm(w.text) in lex]


def _event(
    cfg: dict[str, Any], config_hash: str, n: int, t0: float, t1: float, value: dict[str, Any]
) -> Event:
    return Event(
        id=f"S3-{n:04d}",
        metric="S3",
        t_start=t0,
        t_end=t1,
        value=value,
        evidence_tier="E4",
        measurement_status="M2",
        display="experimental",
        caveat_key=S3_CAVEAT,
        pipeline_version=cfg["pipeline_version"],
        config_hash=config_hash,
    )


def _filler_value(w: Word) -> dict[str, Any]:
    value: dict[str, Any] = {"kind": "filler", "word": w.text}
    if getattr(w, "approx_time", False):
        # Timed decode failed: the time is the start of its audio chunk, not the word itself.
        value["approx_time"] = True
        value["approx_time_caveat_key"] = APPROX_CAVEAT
    return value


def detect_fillers(
    transcript: Transcript, duration_s: float, cfg: dict[str, Any], config_hash: str
) -> FillerResult:
    """S3 events (one per filler plus a summary, last), or a blocked result for M3 sources."""
    if not is_verbatim_source(transcript):
        return FillerResult(
            events=(),
            blocked_metrics=("S3",),
            block_reason="source is not a verbatim engine (stock or prompted Whisper, M3)",
        )
    found = find_fillers(transcript, cfg["fillers"]["lexicon"])
    events = [
        _event(cfg, config_hash, i, w.t0, w.t1, _filler_value(w)) for i, w in enumerate(found)
    ]
    summary = {
        "kind": "summary",
        "count": len(found),
        "per_min": round(len(found) / (duration_s / 60), 2) if duration_s > 0 else None,
        "by_word": dict(Counter(w.text for w in found)),
        "engine": transcript.engine,
    }
    events.append(_event(cfg, config_hash, len(found), 0.0, max(duration_s, 0.0), summary))
    return FillerResult(events=tuple(events))
