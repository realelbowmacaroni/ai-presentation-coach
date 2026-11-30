import pytest

from coach.analyzers.slides_pdf import PdfSlides, reading_overlap
from coach.config import load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline, trim_demux
from coach.testing import fakes

CFG, _ = load_config()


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


def test_trim_demux_shifts_audio_and_frames():
    d = fakes.FakeDemuxer(duration_s=10.0, sample_rate=10, fps=2.0).demux("x")
    t = trim_demux(d, 4.0)
    assert t.duration_s == 6.0 and len(t.audio.samples) == 60
    assert t.frames[0].t == 0.0 and all(f.t >= 0 for f in t.frames)
    assert len(t.frames) == len([f for f in d.frames if f.t >= 4.0])


def test_pipeline_offset_trims_and_skips_d2(tmp_path):
    up = tmp_path / "u" / "r"
    up.mkdir(parents=True)
    (up / "v.mp4").write_bytes(b"x")
    (up / "d.pdf").write_bytes(b"y")
    slots = Slots(
        demuxer=fakes.FakeDemuxer(duration_s=12.0),
        transcriber=fakes.FakeTranscriber(),
        sync=None,
        slides=fakes.FakeSlides(),
    )
    base = {"media_path": str(up / "v.mp4"), "pdf_path": str(up / "d.pdf"), "keep_media": True}
    full = run_pipeline("r", PipelineInputs(**base), slots, CFG)
    out = run_pipeline("r", PipelineInputs(**base, t_start_offset_s=2.0), slots, CFG)
    assert "D2" not in {e["metric"] for e in out["events"]}
    assert "D1" in {e["metric"] for e in out["events"]}
    assert max(e["t_end"] for e in out["events"] if e["t_end"] is not None) <= 10.0
    assert max(e["t_end"] for e in full["events"] if e["t_end"] is not None) > 10.0
    expected = CFG["copy"]["not_assessed"]["d2_auto_sync_unavailable"].format(metric="D2")
    assert expected in out["what_we_did_not_assess"]
