import pytest

from coach.analyzers.slides_pdf import PdfSlides, reading_overlap


def test_overlap_share_and_empty_slide():
    assert reading_overlap("Renewable energy storage", ["energy", "storage"], 4) == 0.667
    assert reading_overlap("the of a", ["x"], 4) is None


def test_pdf_words_per_slide(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "one two three")
    doc.save(tmp_path / "d.pdf")
    deck = PdfSlides().analyze(str(tmp_path / "d.pdf"))
    assert [s.word_count for s in deck.slides] == [3]
