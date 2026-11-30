import pytest

from coach.analyzers.assertion_evidence import (
    LABELS,
    TransportSlideVLM,
    analyze_assertion_evidence,
    parse_vlm_label,
)
from coach.config import load_config
from coach.schemas import Event

CFG, HASH = load_config()
WITH_D1B = {
    **CFG,
    "slides": {
        "d1b": {
            "headline_min_words": 5,
            "evidence_min_area_share": 0.15,
            "bullet_wall_min_lines": 4,
            "bullet_line_max_words": 6,
            "background_drawing_max_share": 0.9,
        }
    },
}

HEADLINE = "Night temperatures in dense cities run several degrees higher"


def _make_pdf(path, pages):
    """pages: list of (list of (text, size), image rect or None, backdrop bool)."""
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for texts, image, backdrop in pages:
        page = doc.new_page(width=960, height=540)
        if backdrop:
            page.draw_rect(page.rect, color=None, fill=(0.95, 0.95, 0.95))
        if image:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False)
            pix.clear_with(180)
            page.insert_image(pymupdf.Rect(*image), pixmap=pix)
        y = 60
        for text, size in texts:
            page.insert_text((40, y), text, fontsize=size)
            y += size * 1.8
    doc.save(path)
    doc.close()
    return path


AE = ([(HEADLINE, 26)], (140, 130, 820, 500), False)
BULLETS = (
    [("Agenda", 30)] + [(f"• point number {i}", 18) for i in range(6)],
    None,
    False,
)
TITLE = ([("Welcome", 40)], None, True)


def _deck(tmp_path):
    return _make_pdf(tmp_path / "deck.pdf", [AE, BULLETS, TITLE])


def test_labels_on_generated_pdf(tmp_path):
    res = analyze_assertion_evidence(_deck(tmp_path), WITH_D1B, HASH)
    assert not res.skipped
    assert [s.label for s in res.slides] == ["assertion_evidence", "bullet_wall", "other"]
    ae = res.slides[0].measures
    assert ae["headline_sentence_like"] is True and ae["evidence_area_share"] > 0.15
    assert res.slides[1].measures["bullet_lines"] >= 4
    # a full-page backdrop is not evidence
    assert res.slides[2].measures["evidence_area_share"] == 0.0
    assert res.deck_share == pytest.approx(1 / 3, abs=1e-3)


def test_sentence_headline_without_visual_is_not_ae(tmp_path):
    pdf = _make_pdf(tmp_path / "t.pdf", [([(HEADLINE, 26)], None, False)])
    res = analyze_assertion_evidence(pdf, WITH_D1B, HASH)
    assert res.slides[0].label == "other"


def test_topic_headline_with_visual_is_not_ae(tmp_path):
    pdf = _make_pdf(tmp_path / "t.pdf", [([("Results:", 26)], (140, 130, 820, 500), False)])
    res = analyze_assertion_evidence(pdf, WITH_D1B, HASH)
    assert res.slides[0].label == "other"


def test_events_are_schema_valid_and_m2(tmp_path):
    res = analyze_assertion_evidence(_deck(tmp_path), WITH_D1B, HASH)
    assert len(res.events) == 4  # three slides plus the summary
    for e in res.events:
        assert Event.model_validate(e.model_dump()) == e
        assert e.metric == "D1b" and e.measurement_status == "M2"
        assert e.evidence_tier == "E1" and e.caveat_key
    kinds = [e.value["kind"] for e in res.events]
    assert kinds == ["window", "window", "window", "summary"]
    assert res.events[-1].value["counts"]["assertion_evidence"] == 1
    assert res.events[-1].value["assertion_evidence_share"] == res.deck_share
    assert "overall_score" not in res.events[-1].value


def test_missing_config_keys_give_no_label(tmp_path):
    # The shipped config now carries slides.d1b (#134); drop it to exercise the missing-keys path.
    no_d1b = {**CFG, "slides": {k: v for k, v in (CFG.get("slides") or {}).items() if k != "d1b"}}
    res = analyze_assertion_evidence(_deck(tmp_path), no_d1b, HASH)
    assert not res.skipped
    assert all(s.label is None for s in res.slides)
    assert res.deck_share is None
    assert res.slides[0].measures["evidence_area_share"] > 0  # raw measures remain


def test_missing_and_bad_pdf_skip(tmp_path):
    assert analyze_assertion_evidence(None, WITH_D1B, HASH).skipped
    assert analyze_assertion_evidence(tmp_path / "nope.pdf", WITH_D1B, HASH).skipped
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    res = analyze_assertion_evidence(bad, WITH_D1B, HASH)
    assert res.skipped and res.reason and res.events == []


# ------------------------------------------------------------------ optional VLM


def test_parse_vlm_label():
    assert parse_vlm_label('noise {"label": "bullet_wall"} tail') == "bullet_wall"
    assert parse_vlm_label('{"label": "great"}') is None
    assert parse_vlm_label("no json") is None
    assert parse_vlm_label(None) is None
    assert set(LABELS) == {"assertion_evidence", "bullet_wall", "other"}


def test_vlm_fake_transport_overrides_and_records_both(tmp_path):
    calls = []

    def transport(png, prompt):
        calls.append((png[:4], prompt))
        return '{"label": "other"}'

    res = analyze_assertion_evidence(
        _deck(tmp_path), WITH_D1B, HASH, vlm=TransportSlideVLM(transport)
    )
    assert len(calls) == 3 and calls[0][0] == b"\x89PNG"
    first = res.events[0].value
    assert first["label"] == "other" and first["heuristic_label"] == "assertion_evidence"
    assert first["vlm_label"] == "other" and first["source"] == "vlm_confirmed"


def test_vlm_failure_keeps_heuristic(tmp_path):
    def boom(png, prompt):
        raise RuntimeError("down")

    res = analyze_assertion_evidence(_deck(tmp_path), WITH_D1B, HASH, vlm=TransportSlideVLM(boom))
    assert [s.label for s in res.slides] == ["assertion_evidence", "bullet_wall", "other"]
    assert res.events[0].value["source"] == "heuristic"


def test_vlm_not_called_by_default(tmp_path):
    res = analyze_assertion_evidence(_deck(tmp_path), WITH_D1B, HASH)
    assert all(s.vlm_label is None for s in res.slides)
