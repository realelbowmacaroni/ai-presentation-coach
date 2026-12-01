"""D1a clutter and D1c contrast are wired into the pipeline (Track A, PDF alone)."""

from dataclasses import replace

import pytest

from coach.config import load_config
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.schemas import Event
from coach.testing import fakes

CFG, _ = load_config()


def _slots(**over):
    base = Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=fakes.FakePose(),
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=fakes.FakeLLM(),
    )
    return replace(base, **over)


def _make_pdf(path, n_pages=3):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for i in range(n_pages):
        page = doc.new_page(width=960, height=540)
        page.insert_text((40, 80), f"Slide {i + 1} title", fontsize=36, color=(0, 0, 0))
        page.insert_text((40, 160), "light grey body text", fontsize=14, color=(0.8, 0.8, 0.8))
    doc.save(path)
    doc.close()


def _upload(tmp_path, pdf_bytes=None, n_pages=3):
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    if pdf_bytes is None:
        _make_pdf(d / "deck.pdf", n_pages)
    else:
        (d / "deck.pdf").write_bytes(pdf_bytes)
    return d


def _run(upload, slots=None, **kw):
    inp = PipelineInputs(
        media_path=str(upload / "video.mp4"),
        pdf_path=str(upload / "deck.pdf"),
        upload_dir=upload.parent,
        metrics_only=True,
        **kw,
    )
    return run_pipeline("r1", inp, slots or _slots(), CFG)


def _static(out):
    return [e for e in out["events"] if e["metric"] in ("D1a", "D1c")]


def test_pdf_run_yields_schema_valid_d1a_d1c_events(tmp_path):
    out = _run(_upload(tmp_path))
    ev = _static(out)
    assert len([e for e in ev if e["metric"] == "D1a"]) == 3
    assert len([e for e in ev if e["metric"] == "D1c"]) == 3
    for e in ev:
        Event.model_validate(e)
        assert e["measurement_status"] == "M2"
        assert e["caveat_key"] in CFG["caveats"]
    assert out.get("overall_score") is None
    assert not any("D1a" in line or "D1c" in line for line in out["what_we_did_not_assess"])


def test_props_run_yields_no_static_events(tmp_path):
    out = _run(_upload(tmp_path), delivery_override="props")
    assert _static(out) == []


def test_voice_only_yields_no_static_events(tmp_path):
    out = _run(_upload(tmp_path), talk_type="voice_only")
    assert _static(out) == []


def test_broken_pdf_adds_one_manifest_line_and_run_completes(tmp_path):
    out = _run(_upload(tmp_path, pdf_bytes=b"not a pdf"))
    assert _static(out) == []
    assert {"S1", "S2"} <= {e["metric"] for e in out["events"]}
    assert len([x for x in out["what_we_did_not_assess"] if "D1a and D1c" in x]) == 1


def test_analyzer_exception_is_listed_not_fatal(tmp_path, monkeypatch):
    from coach.analyzers import pdf_static

    def boom(*a, **k):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(pdf_static, "analyze_pdf_static", boom)
    out = _run(_upload(tmp_path))
    assert _static(out) == []
    lines = out["what_we_did_not_assess"]
    assert any("D1a" in x for x in lines) and any("D1c" in x for x in lines)
    assert not any("secret detail" in x for x in lines)


def test_static_events_do_not_need_the_slide_slot(tmp_path):
    out = _run(_upload(tmp_path), slots=_slots(slides=None, sync=None))
    assert len(_static(out)) == 6
