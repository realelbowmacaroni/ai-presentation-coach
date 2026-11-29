import pytest

from coach.analyzers.slides_pdf import PdfSlides, TypedTimeSync, reading_overlap
from coach.config import load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline, trim_demux
from coach.slots import SlideDeck, SlideMetric, Transcript, Word
from coach.testing import fakes

CFG, _ = load_config()


def words(spec):
    return tuple(Word(w, t, t + 0.4) for w, t in spec)


def test_overlap_share_and_empty_slide():
    assert reading_overlap("Renewable energy storage", ["energy", "storage"], 4) == 0.667
    assert reading_overlap("the of a", ["x"], 4) is None


def test_typed_time_sync_uses_slide_times_only():
    deck = SlideDeck(
        slides=(
            SlideMetric(1, "solar panels efficiency", 3),
            SlideMetric(2, "battery storage costs", 3),
            SlideMetric(3, "no time typed", 3),
        )
    )
    tr = Transcript(
        "e", True, words([("solar", 1.0), ("panels", 2.0), ("battery", 11.0), ("costs", 12.0)])
    )
    sync = TypedTimeSync([0.0, 10.0], 20.0, CFG).sync(deck, tr)
    assert [(s.index, s.t_start, s.t_end) for s in sync.spans] == [(1, 0, 10), (2, 10, 20)]
    assert sync.spans[0].reading_overlap == 0.667 and sync.spans[1].reading_overlap == 0.667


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


def test_pipeline_offset_and_typed_slide_times(tmp_path):
    up = tmp_path / "u" / "r"
    up.mkdir(parents=True)
    (up / "v.mp4").write_bytes(b"x")
    (up / "d.pdf").write_bytes(b"y")
    slots = Slots(
        demuxer=fakes.FakeDemuxer(duration_s=12.0),
        transcriber=fakes.FakeTranscriber(),
        sync=TypedTimeSync(None, 0.0, CFG),
        slides=fakes.FakeSlides(),
    )
    base = {"media_path": str(up / "v.mp4"), "pdf_path": str(up / "d.pdf"), "keep_media": True}
    out = run_pipeline("r", PipelineInputs(**base, t_start_offset_s=2.0, slide_times=[2.0, 6.0]),
                       slots, CFG)
    d2 = [e for e in out["events"] if e["metric"] == "D2"]
    assert [(e["t_start"], e["t_end"]) for e in d2] == [(0.0, 4.0), (4.0, 10.0)]
    no_times = run_pipeline("r", PipelineInputs(**base), slots, CFG)
    assert "D2" not in {e["metric"] for e in no_times["events"]}
    assert any("slide-change times" in line for line in no_times["what_we_did_not_assess"])
