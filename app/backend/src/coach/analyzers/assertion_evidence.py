"""D1b Assertion-Evidence layout (Track A, experimental, optional VLM confirmation).

Each PDF slide gets one label:

``assertion_evidence``  a sentence-like headline plus visual evidence, not a bullet wall
``bullet_wall``         many short text lines below the headline
``other``               neither pattern (a title slide, a topic label, text with no visual)

Deterministic heuristics (PyMuPDF, imported lazily, optional ``pdf`` extra):

* headline: the top-most text block of the page. It is sentence-like when it has at least
  ``headline_min_words`` words and does not end with a colon or start with a bullet marker.
  This is a length rule, not grammar parsing, so a long noun phrase also passes.
* evidence: share of the page area covered by image placements and drawn shapes. Shapes that
  cover at least ``background_drawing_max_share`` of the page (backdrops) are ignored. Overlaps
  count twice, and the sum is capped at 1.0.
* bullet wall: text lines outside the headline that either start with a bullet marker or have
  at most ``bullet_line_max_words`` words; a wall has at least ``bullet_wall_min_lines`` of them.

Every cutoff is read from ``thresholds.yaml`` under ``slides.d1b``. A missing key is not
replaced by a default: the raw measures are still reported and the label is ``None``.

An optional ``SlideLayoutVLM`` (Protocol) may confirm each slide from a rendered image. It is
never called unless the caller passes one. The slide image goes to whatever the adapter's
transport talks to, so the caller must only supply one when external calls are allowed (not in
Metrics-Only mode). A VLM answer that is missing or invalid leaves the heuristic label.

Events are canonical section 4.3 events at M2, evidence tier E1 (learning research). One
``D1b`` window-style event per slide and one summary event with the deck share. The caveat key
is resolved from the gating axes; caveat text stays in the config.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from coach.gating.axes import caveat_key_for, status_for
from coach.gating.manifest import ANALYZER_FAILED, NO_PDF_TRACK_A, Exclusion
from coach.schemas import Event

D1B_TIER = "E1"  # learning evidence (assertion-evidence research), see the metric catalogue
LABELS = ("assertion_evidence", "bullet_wall", "other")
RENDER_DPI = 72  # image sent to the optional VLM; a method detail, not a cutoff
_BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣⁃·*\-–—]|\d{1,2}[.)])\s+")


# ------------------------------------------------------------------ optional VLM


@runtime_checkable
class SlideLayoutVLM(Protocol):
    """Optional confirmation of one slide's layout from its rendered image.

    Return one of ``LABELS`` or ``None`` when there is no usable answer.
    """

    def confirm(self, image_png: bytes, heuristic_label: str | None) -> str | None: ...


# (png bytes, prompt) -> raw model text. Injectable so tests use a fake and no key is needed.
VlmTransport = Callable[[bytes, str], str]

VLM_PROMPT = (
    "You see one presentation slide. Answer with JSON only: "
    '{"label": "assertion_evidence" | "bullet_wall" | "other"}. '
    "assertion_evidence means a full-sentence headline plus a visual (picture, chart, diagram) "
    "as evidence. bullet_wall means a list of short bullet or text lines. other means neither. "
    "Describe the layout only; do not judge quality."
)


class TransportSlideVLM:
    """``SlideLayoutVLM`` over an injected transport. No default transport is shipped."""

    def __init__(self, transport: VlmTransport, prompt: str = VLM_PROMPT) -> None:
        self._transport = transport
        self._prompt = prompt

    def confirm(self, image_png: bytes, heuristic_label: str | None) -> str | None:
        try:
            raw = self._transport(image_png, self._prompt)
        except Exception:  # noqa: BLE001 - a failed call leaves the heuristic label
            return None
        return parse_vlm_label(raw)


def parse_vlm_label(raw: str | None) -> str | None:
    if not raw:
        return None
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return None
    try:
        label = json.loads(m.group(0)).get("label")
    except (ValueError, AttributeError):
        return None
    return label if label in LABELS else None


# ------------------------------------------------------------------ result types


@dataclass(frozen=True)
class SlideLayout:
    index: int
    label: str | None
    heuristic_label: str | None
    vlm_label: str | None
    measures: dict[str, Any]


@dataclass
class AssertionEvidenceResult:
    events: list[Event] = field(default_factory=list)
    slides: list[SlideLayout] = field(default_factory=list)
    deck_share: float | None = None
    skipped: bool = False
    exclusion: Exclusion | None = None
    reason: str | None = None


def _skip(cfg: Mapping[str, Any], ex: Exclusion) -> AssertionEvidenceResult:
    copy = ((cfg.get("copy") or {}).get("not_assessed")) or {}
    template = copy.get(ex.key)
    if template:
        text = str(template).format(metric=ex.metric or "", reason=ex.reason or "").strip()
    else:
        text = " ".join(p for p in (ex.key, ex.metric, ex.reason) if p)
    return AssertionEvidenceResult(skipped=True, exclusion=ex, reason=text)


# ------------------------------------------------------------------ config

_KEYS = (
    "headline_min_words",
    "evidence_min_area_share",
    "bullet_wall_min_lines",
    "bullet_line_max_words",
    "background_drawing_max_share",
)


def _cfg(cfg: Mapping[str, Any]) -> dict[str, float | None]:
    section = ((cfg.get("slides") or {}).get("d1b")) or {}
    return {k: (None if section.get(k) is None else float(section[k])) for k in _KEYS}


# ------------------------------------------------------------------ page measures


def _area(r: Any) -> float:
    return max(r[2] - r[0], 0.0) * max(r[3] - r[1], 0.0)


def _block_lines(block: Mapping[str, Any]) -> list[str]:
    out = []
    for ln in block.get("lines", []):
        text = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
        if text:
            out.append(text)
    return out


def _measure_page(page: Any, c: Mapping[str, float | None]) -> dict[str, Any]:
    rect = page.rect
    page_area = max(rect.width * rect.height, 1e-9)
    blocks = page.get_text("dict")["blocks"]
    text_blocks = [(b, _block_lines(b)) for b in blocks if b.get("type") == 0]
    text_blocks = [(b, ls) for b, ls in text_blocks if ls]
    text_blocks.sort(key=lambda t: (t[0]["bbox"][1], t[0]["bbox"][0]))

    headline = ""
    body_lines: list[str] = []
    if text_blocks:
        top_lines = text_blocks[0][1]
        headline = " ".join(top_lines)
        for _, ls in text_blocks[1:]:
            body_lines.extend(ls)
    headline_words = len(headline.split())
    headline_sentence = (
        None
        if c["headline_min_words"] is None
        else bool(
            headline_words >= c["headline_min_words"]
            and not headline.rstrip().endswith(":")
            and not _BULLET_RE.match(headline)
        )
    )

    covered = sum(_area(b["bbox"]) for b in blocks if b.get("type") == 1)
    max_bg = c["background_drawing_max_share"]
    for d in page.get_drawings():
        a = _area(d["rect"])
        if max_bg is not None and a / page_area >= max_bg:
            continue
        covered += a
    evidence_share = round(min(covered / page_area, 1.0), 4)

    max_words = c["bullet_line_max_words"]
    bullets = 0
    for ln in body_lines:
        if _BULLET_RE.match(ln) or (max_words is not None and len(ln.split()) <= max_words):
            bullets += 1

    return {
        "headline_words": headline_words,
        "headline_sentence_like": headline_sentence,
        "evidence_area_share": evidence_share,
        "body_lines": len(body_lines),
        "bullet_lines": bullets,
    }


def _heuristic_label(m: Mapping[str, Any], c: Mapping[str, float | None]) -> str | None:
    if (
        m["headline_sentence_like"] is None
        or c["evidence_min_area_share"] is None
        or c["bullet_wall_min_lines"] is None
    ):
        return None
    if m["bullet_lines"] >= c["bullet_wall_min_lines"]:
        return "bullet_wall"
    if m["headline_sentence_like"] and m["evidence_area_share"] >= c["evidence_min_area_share"]:
        return "assertion_evidence"
    return "other"


# ------------------------------------------------------------------ events


def _event(
    cfg: Mapping[str, Any], config_hash: str, eid: str, value: dict[str, Any]
) -> Event:
    version = str(cfg["pipeline_version"])
    return Event(
        id=eid,
        metric="D1b",
        t_start=0.0,
        t_end=0.0,
        value=value,
        evidence_tier=D1B_TIER,
        measurement_status=status_for("D1b", version),
        display="experimental",
        caveat_key=caveat_key_for("D1b"),
        pipeline_version=version,
        config_hash=config_hash,
    )


def analyze_assertion_evidence(
    pdf_path: str | Path | None,
    cfg: Mapping[str, Any],
    config_hash: str,
    *,
    vlm: SlideLayoutVLM | None = None,
) -> AssertionEvidenceResult:
    """D1b events per slide plus a deck-share summary. No or unreadable PDF returns a skip."""
    if pdf_path is None or not Path(pdf_path).is_file():
        return _skip(cfg, Exclusion(NO_PDF_TRACK_A, "D1b"))
    try:
        import pymupdf  # lazy: optional dependency
    except ImportError:
        return _skip(cfg, Exclusion(ANALYZER_FAILED, "D1b", "PDF support is not installed"))
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception:  # noqa: BLE001 - any open failure is a skip, never a traceback
        return _skip(cfg, Exclusion(ANALYZER_FAILED, "D1b", "the PDF could not be opened"))
    try:
        if doc.needs_pass or doc.is_encrypted:
            return _skip(cfg, Exclusion(ANALYZER_FAILED, "D1b", "the PDF is password-protected"))
        c = _cfg(cfg)
        result = AssertionEvidenceResult()
        try:
            for i, page in enumerate(doc):
                m = _measure_page(page, c)
                heuristic = _heuristic_label(m, c)
                vlm_label = None
                if vlm is not None:
                    png = page.get_pixmap(dpi=RENDER_DPI, alpha=False).tobytes("png")
                    vlm_label = vlm.confirm(png, heuristic)
                    if vlm_label not in LABELS:
                        vlm_label = None
                label = vlm_label or heuristic
                result.slides.append(SlideLayout(i + 1, label, heuristic, vlm_label, m))
                value = {
                    "kind": "window",
                    "slide": i + 1,
                    "label": label,
                    "heuristic_label": heuristic,
                    "vlm_label": vlm_label,
                    "source": "vlm_confirmed" if vlm_label else "heuristic",
                    **m,
                }
                result.events.append(_event(cfg, config_hash, f"D1b-{i:04d}", value))
        except Exception:  # noqa: BLE001
            return _skip(cfg, Exclusion(ANALYZER_FAILED, "D1b", "the PDF could not be read"))
        labelled = [s.label for s in result.slides if s.label is not None]
        if labelled:
            result.deck_share = round(labelled.count("assertion_evidence") / len(labelled), 4)
        counts = {k: labelled.count(k) for k in LABELS}
        result.events.append(
            _event(
                cfg,
                config_hash,
                "D1b-summary",
                {
                    "kind": "summary",
                    "slides_total": len(result.slides),
                    "slides_labelled": len(labelled),
                    "counts": counts,
                    "assertion_evidence_share": result.deck_share,
                },
            )
        )
        return result
    finally:
        doc.close()
