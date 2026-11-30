"""Slot E2, Track B: automatic slide sync (D2 without typed slide-change times).

``AutoTimeSync`` aligns the timestamped transcript to the PDF slide texts with a
monotonic Viterbi/DTW over short word windows. Each window is scored against each
slide's content-word set (IDF-weighted, so words shared by every slide count
less). The path may stay on a slide, advance to the next one, or skip slides
forward; it never goes back. Confidence is the margin between the best path and
the best path that does not use one of its slides. Below the configured minimum,
no spans are returned and ``last_result.exclusion_key`` names the manifest
exclusion, so a guess is never presented as a measurement.

Typed times always win. The per-window drift array (``SyncResult.drift``) is a
sync helper only (D4): it is never a speaker metric and never reaches a report.
All tunables come from the config mapping (``D2.min_word_len`` and the
``slide_sync`` section); nothing is hard-coded here.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from coach.analyzers.slides_pdf import TypedTimeSync, content_words, reading_overlap, words_in
from coach.slots import SlideDeck, SlideSpan, SlideSync, Transcript, Word

NEG = float("-inf")
EXCLUSION_KEY = "slide_sync_low_confidence"


@dataclass(frozen=True)
class SyncResult:
    """Diagnostics of the last ``sync`` call (internal; not a speaker metric)."""

    mode: str  # "typed" | "auto" | "skipped"
    change_times: tuple[float, ...] = ()  # start of each occupied slide after the first
    slides: tuple[int, ...] = ()  # 1-based indices of the occupied slides, in order
    confidence: float = 0.0
    exclusion_key: str | None = None
    drift: tuple[tuple[float, float], ...] = ()  # D4: (window time, path margin), internal


def _windows(words: Sequence[Word], window_s: float) -> list[list[Word]]:
    out: dict[int, list[Word]] = {}
    for w in words:
        out.setdefault(int((((w.t0 + w.t1) / 2) - words[0].t0) // window_s), []).append(w)
    return [out.get(i, []) for i in range(max(out) + 1)]


def _viterbi(
    scores: list[list[float]], switch: float, skip: float, banned: int | None = None
) -> tuple[float, list[int]]:
    """Best monotone path (stay or jump forward) over ``scores[t][slide]``."""
    n = len(scores[0])
    prev = [NEG if s == banned else -skip * s for s in range(n)]
    back: list[list[int]] = []
    for row in scores:
        cur = [NEG] * n
        ptr = [0] * n
        for s in range(n):
            if s == banned:
                continue
            best, arg = prev[s], s
            for j in range(s):
                v = prev[j] - switch - skip * (s - j - 1)
                if v > best:
                    best, arg = v, j
            if best > NEG:
                cur[s] = best + row[s]
                ptr[s] = arg
        back.append(ptr)
        prev = cur
    end = max(range(n), key=lambda s: prev[s])
    path = [end]
    for ptr in reversed(back[1:]):
        path.append(ptr[path[-1]])
    path.reverse()
    return prev[end], path


class AutoTimeSync:
    """Slot E2 adapter (``coach.slots.SlotE2Sync``) that estimates slide changes."""

    def __init__(
        self,
        cfg: dict[str, Any],
        slide_times: Sequence[float] | None = None,
        duration_s: float | None = None,
    ) -> None:
        self.cfg = cfg
        self.slide_times = [float(t) for t in slide_times or ()]
        self.duration_s = None if duration_s is None else float(duration_s)
        self.min_len = int((cfg.get("D2") or {})["min_word_len"])
        sc = cfg["slide_sync"]
        self.window_s = float(sc["window_s"])
        self.min_confidence = float(sc["min_confidence"])
        self.switch_penalty = float(sc["switch_penalty"])
        self.skip_penalty = float(sc["skip_penalty"])
        self.last_result = SyncResult(mode="skipped", exclusion_key=EXCLUSION_KEY)

    def for_run(self, slide_times: Sequence[float] | None, duration_s: float) -> AutoTimeSync:
        """A copy bound to one run's typed slide times (if any) and duration."""
        return AutoTimeSync(self.cfg, slide_times, duration_s)

    def sync(self, deck: SlideDeck, transcript: Transcript) -> SlideSync:
        if self.slide_times:  # typed times always win
            typed = TypedTimeSync(self.slide_times, self.duration_s or 0.0, self.cfg)
            self.last_result = SyncResult(mode="typed", confidence=1.0)
            return typed.sync(deck, transcript)
        self.last_result, spans = self._auto(deck, transcript)
        return SlideSync(spans=spans)

    def _skip(self, confidence: float = 0.0) -> tuple[SyncResult, tuple[SlideSpan, ...]]:
        return SyncResult("skipped", confidence=confidence, exclusion_key=EXCLUSION_KEY), ()

    def _auto(
        self, deck: SlideDeck, transcript: Transcript
    ) -> tuple[SyncResult, tuple[SlideSpan, ...]]:
        slides = deck.slides
        words = sorted(transcript.words, key=lambda w: w.t0)
        sets = [content_words(s.text, self.min_len) for s in slides]
        if len(slides) < 2 or not words or sum(1 for s in sets if s) < 2:
            return self._skip()
        n = len(slides)
        df: dict[str, int] = {}
        for ws in sets:
            for w in ws:
                df[w] = df.get(w, 0) + 1
        idf = {w: math.log(1 + n / c) for w, c in df.items()}

        wins = _windows(words, self.window_s)
        scores: list[list[float]] = []
        for win in wins:
            spoken = content_words(" ".join(w.text for w in win), self.min_len)
            total = sum(idf.get(w, 1.0) for w in spoken)
            scores.append(
                [sum(idf[w] for w in spoken & ws) / total if total else 0.0 for ws in sets]
            )
        best, path = _viterbi(scores, self.switch_penalty, self.skip_penalty)

        runs: list[tuple[int, int, int]] = []  # (slide index, first window, last window)
        for t, s in enumerate(path):
            if runs and runs[-1][0] == s:
                runs[-1] = (s, runs[-1][1], t)
            else:
                runs.append((s, t, t))
        margins: list[float] = []
        for s, a, b in runs:
            alt, _ = _viterbi(scores, self.switch_penalty, self.skip_penalty, banned=s)
            margins.append(max(0.0, best - alt) / (b - a + 1))
        confidence = round(min(1.0, min(margins)), 3)
        if confidence < self.min_confidence:
            return self._skip(confidence)

        t_first = words[0].t0
        t_end = self.duration_s if self.duration_s is not None else words[-1].t1
        starts: list[float] = [0.0]
        for _, a, _b in runs[1:]:
            first = next((w for w in wins[a] if w), None)
            starts.append(first.t0 if first else t_first + a * self.window_s)
        spans = []
        for k, (s, _a, _b) in enumerate(runs):
            t1 = starts[k + 1] if k + 1 < len(runs) else t_end
            share = reading_overlap(slides[s].text, words_in(words, starts[k], t1), self.min_len)
            spans.append(
                SlideSpan(index=slides[s].index, t_start=starts[k], t_end=t1, reading_overlap=share)
            )
        drift = tuple(
            (t_first + t * self.window_s, round(margins[_run_of(runs, t)], 3))
            for t in range(len(wins))
        )
        result = SyncResult(
            mode="auto",
            change_times=tuple(starts[1:]),
            slides=tuple(slides[s].index for s, _, _ in runs),
            confidence=confidence,
            drift=drift,
        )
        return result, tuple(spans)


def _run_of(runs: list[tuple[int, int, int]], t: int) -> int:
    return next(i for i, (_, a, b) in enumerate(runs) if a <= t <= b)
