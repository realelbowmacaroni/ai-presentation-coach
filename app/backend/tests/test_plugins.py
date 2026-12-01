"""Tier 2 plug-in toggles (config ``plugins``). Fakes only; nothing is networked."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from coach.analyzers import assertion_evidence as ae
from coach.analyzers import illustrators
from coach.analyzers.facing import HeadSample
from coach.config import compute_hash, load_config
from coach.gating import manifest as mf
from coach.pipeline import PipelineInputs, Slots, run_pipeline
from coach.slots import LandmarkTrack, PoseSample
from coach.testing import fakes

CFG, _ = load_config()
PLUGINS = ("S5", "D1b", "D2", "D3", "B2", "B3")
_DISABLED_TEMPLATE = CFG["copy"]["not_assessed"]["plugin_disabled"]


class _Disabled:
    """The configured line with the plain name filled in beside the metric id."""

    @staticmethod
    def format(metric: str, **_: str) -> str:
        names = CFG["legend"]["metric_names"]
        return _DISABLED_TEMPLATE.format(metric=metric, metric_name=names[metric])


DISABLED_LINE = _Disabled()


def cfg_with(**toggles: bool) -> dict:
    """All plug-ins on (so each test sees the full set), then the given overrides."""
    cfg = copy.deepcopy(CFG)
    cfg["plugins"].update({p: True for p in PLUGINS})
    cfg["plugins"].update(toggles)
    return cfg


# Research-gated plug-ins stay off by default until their gate clears (#282, blockers.md Part 2).
GATED = ("B2", "D2", "D3")
ALL_ON = cfg_with()


class MovingPose:
    """Wrists swing so B1 has energy and B2 selects a clip."""

    def track(self, frames):
        samples = tuple(
            PoseSample(
                t=f.t,
                person_detected=True,
                left_wrist=(0.3 + 0.2 * (f.index % 2), 0.5),
                right_wrist=(0.7, 0.5 - 0.2 * (f.index % 2)),
                shoulder_width=0.4,
            )
            for f in frames
        )
        return LandmarkTrack(samples=samples, framing_ok=True)


class FakeFace:
    def track(self, frames):
        return [HeadSample(t=f.t, yaw_deg=5.0, pitch_deg=2.0) for f in frames]


class CountingVLM:
    def __init__(self):
        self.calls = 0

    def confirm(self, png: bytes, heuristic: str):
        self.calls += 1


class Counter:
    b2_calls = 0


@pytest.fixture
def b2_counter(monkeypatch):
    counter = Counter()

    class CountingClassifier:
        def __init__(self, *a, **kw):
            pass

        def classify(self, clips):
            counter.b2_calls += 1
            return fakes.FakeClassifier().classify(clips)

    class FakeFrames:
        def __init__(self, path):
            pass

        def __call__(self, t, px):
            return b"\xff\xd8"

        def close(self):
            pass

    monkeypatch.setattr(illustrators, "IllustratorClassifier", CountingClassifier)
    monkeypatch.setattr(illustrators, "VideoFrameSource", FakeFrames)
    return counter


@pytest.fixture
def upload(tmp_path):
    d = tmp_path / "uploads" / "r1"
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(b"x")
    (d / "deck.pdf").write_bytes(b"y")
    return d


@pytest.fixture(autouse=True)
def fake_d1b(monkeypatch):
    """D1b stand-in (no PDF library needed): emits one event and asks the VLM if one is passed."""

    def analyze(pdf_path, cfg, config_hash, *, vlm=None):
        label = vlm.confirm(b"png", "other") if vlm is not None else None
        result = ae.AssertionEvidenceResult()
        result.events.append(
            ae._event(cfg, config_hash, "D1b-0000", {"kind": "window", "slide": 1, "label": label or "other"})
        )
        return result

    monkeypatch.setattr(ae, "analyze_assertion_evidence", analyze)


def slots(**over):
    base = Slots(
        demuxer=fakes.FakeDemuxer(),
        transcriber=fakes.FakeTranscriber(),
        prosody=fakes.FakeProsody(),
        pose=MovingPose(),
        face=FakeFace(),
        b2={"provider": "openai", "model": "m", "key": "test"},
        slides=fakes.FakeSlides(),
        sync=fakes.FakeSync(),
        llm=fakes.FakeLLM(),
    )
    return replace(base, **over)


def run_with(upload, cfg, sl, **kw):
    inputs = PipelineInputs(
        media_path=str(upload / "video.mp4"),
        pdf_path=str(upload / "deck.pdf"),
        upload_dir=upload.parent,
        keep_media=True,
        **kw,
    )
    return run_pipeline("r1", inputs, sl, cfg)


def metrics(out):
    return {e["metric"] for e in out["events"]}


def test_default_config_keeps_gated_plugins_off():
    for p in PLUGINS:
        assert CFG["plugins"][p] is (p not in GATED), p


def test_default_config_skips_and_lists_gated_plugins(upload, b2_counter):
    out = run_with(upload, CFG, slots())
    assert not (set(GATED) & metrics(out))
    assert (set(PLUGINS) - set(GATED)) <= metrics(out)
    assert b2_counter.b2_calls == 0
    for p in GATED:
        assert DISABLED_LINE.format(metric=p) in out["what_we_did_not_assess"]
    assert out["overall_score"] is None


def test_all_on_config_runs_every_plugin(upload, b2_counter):
    out = run_with(upload, ALL_ON, slots())
    assert set(PLUGINS) <= metrics(out)
    assert b2_counter.b2_calls == 1
    assert not any("switched off" in line for line in out["what_we_did_not_assess"])


@pytest.mark.parametrize("plugin", PLUGINS)
def test_disabled_plugin_absent_and_listed(upload, b2_counter, plugin):
    out = run_with(upload, cfg_with(**{plugin: False}), slots())
    assert plugin not in metrics(out)
    assert (set(PLUGINS) - {plugin}) <= metrics(out)
    expected = DISABLED_LINE.format(metric=plugin, reason="", provider="").strip()
    assert expected in out["what_we_did_not_assess"]
    assert sum("switched off" in line for line in out["what_we_did_not_assess"]) == 1
    assert out["overall_score"] is None


def test_all_disabled_still_runs_core_metrics(upload, b2_counter):
    out = run_with(upload, cfg_with(**{p: False for p in PLUGINS}), slots())
    assert not (set(PLUGINS) & metrics(out))
    assert {"S1", "S2", "S3", "S4", "B1", "D1"} <= metrics(out)
    assert sum("switched off" in line for line in out["what_we_did_not_assess"]) == len(PLUGINS)
    assert b2_counter.b2_calls == 0


def test_manifest_uses_configured_copy():
    out = mf.build_manifest(CFG, exclusions=[mf.Exclusion(mf.PLUGIN_DISABLED, "B2")])
    assert DISABLED_LINE.format(metric="B2") in out
    assert mf.PLUGIN_DISABLED in CFG["copy"]["not_assessed"]


def test_metrics_only_wins_over_enabled_plugins(upload, b2_counter):
    vlm, llm = CountingVLM(), fakes.FakeLLM()
    # Baseline: not Metrics-Only, plug-ins on -> B2 classifier and D1b VLM are used.
    run_with(upload, ALL_ON, slots(d1b_vlm=vlm))
    assert b2_counter.b2_calls == 1 and vlm.calls >= 1
    b2_counter.b2_calls, vlm.calls = 0, 0
    out = run_with(upload, ALL_ON, slots(d1b_vlm=vlm, llm=llm), metrics_only=True)
    assert b2_counter.b2_calls == 0
    assert vlm.calls == 0
    assert "B2" not in metrics(out)
    assert "D1b" in metrics(out)  # local heuristic still runs; only the outside call is off


def test_config_hash_changes_when_a_toggle_flips():
    base = compute_hash(ALL_ON)
    assert compute_hash(copy.deepcopy(ALL_ON)) == base
    hashes = {compute_hash(cfg_with(**{p: False})) for p in PLUGINS}
    assert base not in hashes and len(hashes) == len(PLUGINS)


def test_run_stamps_toggle_specific_hash(upload, b2_counter):
    a = run_with(upload, CFG, slots())
    b = run_with(upload, cfg_with(B3=False), slots())
    ha = {e["config_hash"] for e in a["events"]}
    hb = {e["config_hash"] for e in b["events"]}
    assert ha == {compute_hash(CFG)} and hb == {compute_hash(cfg_with(B3=False))}
