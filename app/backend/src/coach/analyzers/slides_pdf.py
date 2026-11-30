"""Slots E1 and E2: static PDF slide metrics (D1) and spoken overlap (D2).

E1 counts words per slide with PyMuPDF (imported lazily, optional ``pdf`` extra).
E2 (audio-to-PDF sync) has no adapter yet; the pipeline lists D2 as not measured.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from coach.slots import SlideDeck, SlideMetric, Word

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

