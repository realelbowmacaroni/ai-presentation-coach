import copy
import re

import pytest

from coach.analyzers.pdf_static import analyze_pdf_static, contrast_ratio
from coach.config import load_config

CFG, HASH = load_config()

WITH_D1C = {
    **CFG,
    "slides": {
        "d1c": {
            "min_contrast_ratio": 4.5,
            "small_text_pt": 18,
            "large_min_contrast_ratio": 3.0,
            "large_text_pt": 24,
            "large_bold_text_pt": 18,
        }
    },
}


def _make_pdf(path, pages):
    """pages: list of (list of (text, size, rgb 0-1 tuple), n_rects, n_images)."""
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for texts, n_rects, n_images in pages:
        page = doc.new_page(width=960, height=540)
        for i in range(n_rects):
            page.draw_rect(pymupdf.Rect(10 + 20 * i, 500, 25 + 20 * i, 520), color=(0, 0, 1))
        for i in range(n_images):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False)
            pix.clear_with(200)
            page.insert_image(pymupdf.Rect(800, 10 + 30 * i, 830, 35 + 30 * i), pixmap=pix)
        y = 60
        for text, size, rgb in texts:
            page.insert_text((40, y), text, fontsize=size, color=rgb)
            y += size * 1.6
    doc.save(path)
    doc.close()
    return path


def _by_metric(result, metric):
    return [e for e in result.events if e.metric == metric]


def test_density_on_generated_pdf(tmp_path):
    sparse = ([("Title", 40, (0, 0, 0))], 0, 0)
    dense_lines = [("alpha beta gamma delta epsilon zeta eta theta iota kappa", 14, (0, 0, 0))] * 20
    dense = (dense_lines, 6, 2)
    pdf = _make_pdf(tmp_path / "deck.pdf", [sparse, dense])
    res = analyze_pdf_static(pdf, WITH_D1C, HASH)
    assert not res.skipped and len(res.slides) == 2
    a1, a2 = res.slides[0].d1a, res.slides[1].d1a
    assert a2["words"] > a1["words"] and a1["words"] == 1 and a2["words"] == 200
    assert a2["text_area_share"] > a1["text_area_share"]
    assert a2["words_per_sq_inch"] > a1["words_per_sq_inch"]
    assert a2["elements_total"] > a1["elements_total"]
    assert a2["drawings"] >= 6 and a2["images"] == 2 and a2["text_blocks"] >= 1
    assert a2["elements_total"] == a2["text_blocks"] + a2["images"] + a2["drawings"]
    assert len(_by_metric(res, "D1a")) == 2 and len(_by_metric(res, "D1c")) == 2


def test_contrast_ratio_known_colours(tmp_path):
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)
    assert contrast_ratio((255, 255, 255), (0, 0, 0)) == pytest.approx(21.0)
    assert contrast_ratio((10, 20, 30), (10, 20, 30)) == pytest.approx(1.0)
    assert contrast_ratio((0x77, 0x77, 0x77), (255, 255, 255)) == pytest.approx(4.48, abs=0.01)

    light = ([("pale grey words on white", 24, (0.85, 0.85, 0.85))], 0, 0)
    dark = ([("black words on white", 24, (0, 0, 0))], 0, 0)
    pdf = _make_pdf(tmp_path / "contrast.pdf", [light, dark])
    res = analyze_pdf_static(pdf, WITH_D1C, HASH)
    low, high = res.slides[0].d1c, res.slides[1].d1c
    assert low["min_ratio"] < 2.0
    assert high["min_ratio"] > 15.0
    assert low["share_chars_below"] == 1.0
    assert high["share_chars_below"] == 0.0


def test_small_text_count_uses_configured_size(tmp_path):
    pdf = _make_pdf(
        tmp_path / "small.pdf",
        [([("tiny text", 8, (0, 0, 0)), ("big text", 40, (0, 0, 0))], 0, 0)],
    )
    res = analyze_pdf_static(pdf, WITH_D1C, HASH)
    assert res.slides[0].d1c["small_text_spans"] == 1
    assert res.slides[0].d1c["min_font_pt"] == 8.0


def test_no_pdf_returns_skip_not_error(tmp_path):
    for target in (None, tmp_path / "missing.pdf"):
        res = analyze_pdf_static(target, CFG, HASH)
        assert res.skipped and res.events == []
        assert res.exclusion.key == "no_pdf_track_a"
        assert res.reason == CFG["copy"]["not_assessed"]["no_pdf_track_a"].format(metric="D1")


def test_unreadable_pdf_returns_skip_with_reason(tmp_path):
    broken_pdf = tmp_path / "broken.pdf"
    broken_pdf.write_bytes(b"this is not a pdf")
    res = analyze_pdf_static(broken_pdf, CFG, HASH)
    assert res.skipped and res.events == []
    assert res.exclusion.key == "analyzer_failed" and res.reason


def test_encrypted_pdf_returns_skip(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "secret")
    out = tmp_path / "locked.pdf"
    doc.save(str(out), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    doc.close()
    res = analyze_pdf_static(out, CFG, HASH)
    assert res.skipped and res.events == []
    assert res.exclusion is not None and res.exclusion.key == "analyzer_failed"
    assert "password" in res.exclusion.reason


def test_events_are_m2_with_caveat_from_config_and_no_verdict_words(tmp_path):
    pdf = _make_pdf(tmp_path / "e.pdf", [([("hello there", 24, (0, 0, 0))], 1, 0)])
    res = analyze_pdf_static(pdf, WITH_D1C, HASH)
    assert {e.metric for e in res.events} == {"D1a", "D1c"}
    for e in res.events:
        assert e.measurement_status == "M2" and e.evidence_tier == "E3"
        assert e.caveat_key == "slide_density" and e.caveat_key in CFG["caveats"]
        assert e.config_hash == HASH and e.pipeline_version == CFG["pipeline_version"]
        assert e.t_start == 0.0 and e.t_end == 0.0 and e.value["slide"] == 1
        assert not re.search(r"\b(good|bad|poor)\b|aim for", str(e.model_dump()), re.IGNORECASE)


def test_missing_threshold_keys_give_none_flags_not_an_exception(tmp_path):
    cfg = copy.deepcopy(CFG)
    cfg.pop("slides", None)
    pdf = _make_pdf(tmp_path / "n.pdf", [([("pale words", 12, (0.9, 0.9, 0.9))], 0, 0)])
    res = analyze_pdf_static(pdf, cfg, HASH)
    d1c = res.slides[0].d1c
    assert d1c["share_chars_below"] is None and d1c["small_text_spans"] is None
    assert d1c["min_ratio"] is not None and d1c["min_font_pt"] == 12.0
