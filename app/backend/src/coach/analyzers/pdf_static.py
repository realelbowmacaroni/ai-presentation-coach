"""Slot E1 static PDF metrics: D1a clutter and D1c contrast (Track A, no video sync).

Per slide (PDF page) this computes, with PyMuPDF (imported lazily, optional ``pdf`` extra):

D1a clutter
    ``words``: whitespace-separated words of the page text.
    ``text_area_share``: summed area of the text-block boxes divided by the page area
    (capped at 1.0; overlapping boxes count twice).
    ``words_per_sq_inch``: ``words`` divided by the page area in square inches (72 pt = 1 in).
    ``text_blocks``, ``images`` (image placements), ``drawings`` (vector paths from
    ``get_drawings``) and ``elements_total`` (their sum).

D1c contrast
    For each text span the WCAG 2.x contrast ratio between the span colour (from
    ``get_text("dict")``) and an estimated background. The relative-luminance and
    contrast-ratio formulas are WCAG definitions, not thresholds, so they live in code.
    Background estimate: the page is rendered once at a low DPI; for each span the pixels in
    its box are collected, pixels close to the text colour are discarded (they are the glyphs
    themselves), and the dominant remaining colour (most populated 4-bit-per-channel bin,
    averaged) is the background. If every pixel in the box looks like text, a one-pixel
    ring just outside the box is used instead.
    Limits: gradients, photos and semi-transparent overlays give a single dominant colour, not
    a per-glyph truth; very small text can blur into its background at low DPI; text drawn as
    vector paths or images (not real text) has no span and is not measured.
    Reported per slide: ``min_ratio``, ``share_chars_below`` (share of non-space characters whose
    span ratio is under the configured minimum), ``small_text_spans`` (spans smaller than
    the configured size) and ``min_font_pt``.

Every cutoff comes from ``thresholds.yaml`` under ``slides.d1c``. A missing key is not
replaced by a default: the raw numbers are still reported and the matching flag fields are
``None``. Keys read:
    min_contrast_ratio        spans below this ratio count in ``share_chars_below``
    small_text_pt             spans under this size count in ``small_text_spans``
    large_min_contrast_ratio, large_text_pt, large_bold_text_pt
                              optional; when all three are set, large text is held to
                              ``large_min_contrast_ratio`` instead of ``min_contrast_ratio``.

Events are canonical section 4.3 events at M2, with the caveat key resolved from the gating
axes (the caveat text itself stays in the config). No file means a skip result, never an error.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from coach.gating.axes import caveat_key_for, status_for
from coach.gating.manifest import ANALYZER_FAILED, NO_PDF_TRACK_A, Exclusion
from coach.schemas import Event

D1_TIER = "E3"  # same tier the pipeline gives static slide metrics
RENDER_DPI = 36  # sampling resolution; a method detail, not a behavioural cutoff
_TEXT_PIXEL_TOLERANCE = 96  # summed |dR|+|dG|+|dB| under which a pixel counts as the glyph
_BOLD_FLAG = 16  # PyMuPDF span flag bit for bold


# ------------------------------------------------------------------ WCAG definitions


def _linear(channel_8bit: float) -> float:
    c = channel_8bit / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[float, float, float]) -> float:
    """WCAG 2.x relative luminance of an sRGB colour with 0-255 channels."""
    r, g, b = (_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    """WCAG 2.x contrast ratio between two sRGB colours, from 1.0 to 21.0."""
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# ------------------------------------------------------------------ result types


@dataclass(frozen=True)
class SlideStatic:
    index: int
    d1a: dict[str, Any]
    d1c: dict[str, Any]


@dataclass
class PdfStaticResult:
    events: list[Event] = field(default_factory=list)
    slides: list[SlideStatic] = field(default_factory=list)
    skipped: bool = False
    exclusion: Exclusion | None = None
    reason: str | None = None  # manifest text for the skip, read from the config copy


def _skip(cfg: Mapping[str, Any], ex: Exclusion) -> PdfStaticResult:
    copy = ((cfg.get("copy") or {}).get("not_assessed")) or {}
    template = copy.get(ex.key)
    if template:
        text = str(template).format(metric=ex.metric or "", reason=ex.reason or "").strip()
    else:
        text = " ".join(p for p in (ex.key, ex.metric, ex.reason) if p)
    return PdfStaticResult(skipped=True, exclusion=ex, reason=text)


# ------------------------------------------------------------------ config


def _d1c_cfg(cfg: Mapping[str, Any]) -> dict[str, float | None]:
    section = ((cfg.get("slides") or {}).get("d1c")) or {}
    keys = (
        "min_contrast_ratio",
        "small_text_pt",
        "large_min_contrast_ratio",
        "large_text_pt",
        "large_bold_text_pt",
    )
    return {k: (None if section.get(k) is None else float(section[k])) for k in keys}


def _required_ratio(c: Mapping[str, float | None], size: float, bold: bool) -> float | None:
    base = c["min_contrast_ratio"]
    large_ratio = c["large_min_contrast_ratio"]
    large_pt = c["large_bold_text_pt"] if bold else c["large_text_pt"]
    if base is None or large_ratio is None or large_pt is None:
        return base
    if c["large_text_pt"] is None or c["large_bold_text_pt"] is None:
        return base
    return large_ratio if size >= large_pt else base


# ------------------------------------------------------------------ page measures


def _rgb_from_int(color: int) -> tuple[int, int, int]:
    return (color >> 16) & 255, (color >> 8) & 255, color & 255


def _background(
    pix: Any, rect: tuple[float, float, float, float], text_rgb: tuple[int, int, int], scale: float
) -> tuple[float, float, float] | None:
    w, h, n = pix.width, pix.height, pix.n
    data = pix.samples

    def px(x: int, y: int) -> tuple[int, int, int]:
        i = (y * w + x) * n
        return data[i], data[i + 1], data[i + 2]

    x0 = max(0, int(rect[0] * scale))
    y0 = max(0, int(rect[1] * scale))
    x1 = min(w, max(x0 + 1, int(rect[2] * scale + 0.999)))
    y1 = min(h, max(y0 + 1, int(rect[3] * scale + 0.999)))
    if x0 >= w or y0 >= h:
        return None

    def far_from_text(p: tuple[int, int, int]) -> bool:
        return sum(abs(p[i] - text_rgb[i]) for i in range(3)) > _TEXT_PIXEL_TOLERANCE

    inside = [px(x, y) for y in range(y0, y1) for x in range(x0, x1)]
    pixels = [p for p in inside if far_from_text(p)]
    if not pixels:  # box is all glyph colour: look just outside it
        rx0, ry0, rx1, ry1 = max(0, x0 - 1), max(0, y0 - 1), min(w, x1 + 1), min(h, y1 + 1)
        ring = [
            px(x, y)
            for y in range(ry0, ry1)
            for x in range(rx0, rx1)
            if not (x0 <= x < x1 and y0 <= y < y1)
        ]
        pixels = [p for p in ring if far_from_text(p)] or ring
    if not pixels:
        return None
    top = Counter((p[0] >> 4, p[1] >> 4, p[2] >> 4) for p in pixels).most_common(1)[0][0]
    members = [p for p in pixels if (p[0] >> 4, p[1] >> 4, p[2] >> 4) == top]
    m = len(members)
    return (
        sum(p[0] for p in members) / m,
        sum(p[1] for p in members) / m,
        sum(p[2] for p in members) / m,
    )


def _measure_page(
    page: Any, c: Mapping[str, float | None], dpi: int
) -> tuple[dict[str, Any], dict[str, Any]]:
    rect = page.rect
    area_pt2 = max(rect.width * rect.height, 1e-9)
    blocks = page.get_text("dict")["blocks"]
    text_blocks = [b for b in blocks if b.get("type") == 0]
    image_blocks = [b for b in blocks if b.get("type") == 1]
    drawings = page.get_drawings()
    words = len(page.get_text().split())
    text_area = sum(
        max(b["bbox"][2] - b["bbox"][0], 0) * max(b["bbox"][3] - b["bbox"][1], 0)
        for b in text_blocks
    )
    d1a = {
        "words": words,
        "text_area_share": round(min(text_area / area_pt2, 1.0), 4),
        "words_per_sq_inch": round(words / (area_pt2 / 5184.0), 3),
        "text_blocks": len(text_blocks),
        "images": len(image_blocks),
        "drawings": len(drawings),
        "elements_total": len(text_blocks) + len(image_blocks) + len(drawings),
    }

    spans = [
        s
        for b in text_blocks
        for ln in b.get("lines", [])
        for s in ln.get("spans", [])
        if s.get("text", "").strip()
    ]
    pix = None
    scale = dpi / 72.0
    ratios: list[tuple[float, int, float | None]] = []  # (ratio, chars, required)
    small = 0
    sizes: list[float] = []
    for s in spans:
        size = float(s.get("size", 0.0))
        sizes.append(size)
        small_pt = c["small_text_pt"]
        if small_pt is not None and size < small_pt:
            small += 1
        if pix is None:
            import pymupdf  # lazy: optional dependency

            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        text_rgb = _rgb_from_int(int(s.get("color", 0)))
        bg = _background(pix, s["bbox"], text_rgb, scale)
        if bg is None:
            continue
        bold = bool(int(s.get("flags", 0)) & _BOLD_FLAG) or "bold" in str(s.get("font", "")).lower()
        ratios.append(
            (
                contrast_ratio(text_rgb, bg),
                len(s["text"].replace(" ", "")),
                _required_ratio(c, size, bold),
            )
        )
    total_chars = sum(n for _, n, _ in ratios)
    share: float | None
    if c["min_contrast_ratio"] is None or not total_chars:
        share = None
    else:
        below = sum(n for r, n, req in ratios if req is not None and r < req)
        share = round(below / total_chars, 4)
    d1c = {
        "spans_measured": len(ratios),
        "min_ratio": round(min(r for r, _, _ in ratios), 2) if ratios else None,
        "share_chars_below": share,
        "small_text_spans": small if c["small_text_pt"] is not None else None,
        "min_font_pt": round(min(sizes), 1) if sizes else None,
        "method": "wcag2_dominant_background_estimate",
    }
    return d1a, d1c


# ------------------------------------------------------------------ events


def _event(
    cfg: Mapping[str, Any], config_hash: str, metric: str, n: int, value: dict[str, Any]
) -> Event:
    version = str(cfg["pipeline_version"])
    return Event(
        id=f"{metric}-{n:04d}",
        metric=metric,
        t_start=0.0,
        t_end=0.0,
        value=value,
        evidence_tier=D1_TIER,
        measurement_status=status_for(metric, version),
        display="measured",
        caveat_key=caveat_key_for(metric),
        pipeline_version=version,
        config_hash=config_hash,
    )


def analyze_pdf_static(
    pdf_path: str | Path | None,
    cfg: Mapping[str, Any],
    config_hash: str,
    *,
    dpi: int = RENDER_DPI,
) -> PdfStaticResult:
    """D1a and D1c events for each slide. No PDF or an unreadable PDF returns a skip."""
    both = "D1a and D1c"
    if pdf_path is None or not Path(pdf_path).is_file():
        return _skip(cfg, Exclusion(NO_PDF_TRACK_A, "D1"))
    try:
        import pymupdf  # lazy: optional dependency
    except ImportError:
        return _skip(cfg, Exclusion(ANALYZER_FAILED, both, "PDF support is not installed"))
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception:  # noqa: BLE001 - any open failure is a skip, never a traceback
        return _skip(cfg, Exclusion(ANALYZER_FAILED, both, "the PDF could not be opened"))
    try:
        if doc.needs_pass or doc.is_encrypted:
            return _skip(cfg, Exclusion(ANALYZER_FAILED, both, "the PDF is password-protected"))
        c = _d1c_cfg(cfg)
        result = PdfStaticResult()
        try:
            for i, page in enumerate(doc):
                d1a, d1c = _measure_page(page, c, dpi)
                result.slides.append(SlideStatic(i + 1, d1a, d1c))
                result.events.append(_event(cfg, config_hash, "D1a", i, {"slide": i + 1, **d1a}))
                result.events.append(_event(cfg, config_hash, "D1c", i, {"slide": i + 1, **d1c}))
        except Exception:  # noqa: BLE001
            return _skip(cfg, Exclusion(ANALYZER_FAILED, both, "the PDF could not be read"))
        return result
    finally:
        doc.close()
