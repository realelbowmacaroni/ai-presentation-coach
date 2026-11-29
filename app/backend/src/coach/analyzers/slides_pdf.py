"""Slots E1 and E2: static PDF slide metrics (D1) and spoken overlap (D2).

E1 counts words per slide with PyMuPDF (imported lazily, optional ``pdf`` extra).
E2 uses the slide-change times the speaker typed at intake: it never detects slide
changes from video. A slide without a typed time gets no span and no D2 value.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from coach.slots import SlideDeck, SlideMetric, SlideSpan, SlideSync, Transcript, Word

# Common English function words, ignored when comparing slide text with speech.
STOP = frozenset(
    ["a", "about", "above", "after", "again", "all", "also", "am", "an", "and", "any", "are", "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by", "can", "could", "did", "do", "does", "doing", "down", "during", "each", "few", "for", "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers", "him", "his", "how", "i", "if", "in", "into", "is", "it", "its", "just", "me", "more", "most", "my", "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or", "other", "our", "out", "over", "own", "same", "she", "should", "so", "some", "such", "than", "that", "the", "their", "them", "then", "there", "these", "they", "this", "those", "through", "to", "too", "under", "until", "up", "very", "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom", "why", "will", "with", "would", "you", "your", "yours", "yourself", "thats", "like", "really", "let", "lets", "going", "get", "got", "today"]
)


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def content_words(text: str, min_len: int) -> set[str]:
    out: set[str] = set()
    for w in tokens(text):
        w = w.strip("'")
        if len(w) >= min_len and w not in STOP:
            out.add(w)
    return out


def reading_overlap(slide_text: str, spoken: Sequence[str], min_len: int) -> float | None:
    """Share of the slide's content words that were spoken while it was up."""
    slide_words = content_words(slide_text, min_len)
    if not slide_words:
        return None
    spoken_words = content_words(" ".join(spoken), min_len)
    return round(len(slide_words & spoken_words) / len(slide_words), 3)


def words_in(words: Sequence[Word], t0: float, t1: float) -> list[str]:
    return [w.text for w in words if t0 <= (w.t0 + w.t1) / 2 < t1]


class PdfSlides:
    """Slot E1 adapter (``coach.slots.SlotE1Slides``)."""

    def analyze(self, pdf_path: str) -> SlideDeck:
        import pymupdf  # lazy: optional dependency

        doc = pymupdf.open(pdf_path)
        try:
            texts = [page.get_text().strip() for page in doc]
        finally:
            doc.close()
        return SlideDeck(
            slides=tuple(
                SlideMetric(index=i + 1, text=t, word_count=len(re.findall(r"\S+", t)))
                for i, t in enumerate(texts)
            )
        )


class TypedTimeSync:
    """Slot E2 adapter (``coach.slots.SlotE2Sync``) driven by typed slide times.

    ``slide_times`` are the start times (seconds, in the analysed timeline) of
    slides 1..n. The last typed slide runs to ``duration_s``.
    """

    def __init__(
        self, slide_times: Sequence[float] | None, duration_s: float, cfg: dict[str, Any]
    ) -> None:
        self.slide_times = [float(t) for t in slide_times or ()]
        self.duration_s = float(duration_s)
        self.cfg = cfg
        self.min_len = int((cfg.get("D2") or {})["min_word_len"])

    def for_run(self, slide_times: Sequence[float] | None, duration_s: float) -> TypedTimeSync:
        """A copy bound to one run's slide times and analysed duration."""
        return TypedTimeSync(slide_times, duration_s, self.cfg)

    def sync(self, deck: SlideDeck, transcript: Transcript) -> SlideSync:
        spans: list[SlideSpan] = []
        n_t = len(self.slide_times)
        for i, slide in enumerate(deck.slides):
            if i >= n_t:
                break
            t0 = self.slide_times[i]
            t1 = self.slide_times[i + 1] if i + 1 < n_t else self.duration_s
            share = reading_overlap(slide.text, words_in(transcript.words, t0, t1), self.min_len)
            spans.append(SlideSpan(index=slide.index, t_start=t0, t_end=t1, reading_overlap=share))
        return SlideSync(spans=tuple(spans))
