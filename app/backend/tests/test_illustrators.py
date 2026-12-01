"""Slot F (B2) tests. Transport is a fake; nothing is networked except optional slow live checks."""

from __future__ import annotations

import base64
import json
import os

import pytest

from coach.analyzers import illustrators as ill
from coach.analyzers.illustrators import (
    B2Params,
    ConsentError,
    IllustratorClassifier,
    analyze,
    band,
    build_events,
    build_prompt,
    parse_label,
    select_segments,
)
from coach.analyzers.llm_byok import LLMError, LLMTransportError, MetricsOnlyError
from coach.schemas import Event
from coach.slots import ClipLabel, ClipRef, SlotFClassifier, Word

P = B2Params.from_config(None)
JPEG = b"\xff\xd8fake-jpeg\xff\xd9"


def params(**kw):
    return B2Params(**{**P.__dict__, **kw})


def bins(*energies, bin_s=5.0):
    return [
        {"t_start": i * bin_s, "t_end": (i + 1) * bin_s, "energy": e}
        for i, e in enumerate(energies)
    ]


def labels(*names):
    return tuple(ClipLabel(i * 10.0, (i + 1) * 10.0, n) for i, n in enumerate(names))


# ------------------------------------------------------------ selection


def test_select_picks_top_energy_in_time_order():
    # 10 s segments = two 5 s bins each; means 1, 5, 3, 4
    clips = select_segments(bins(1, 1, 5, 5, 3, 3, 4, 4), params(max_segments=2))
    assert clips == (ClipRef(10.0, 20.0), ClipRef(30.0, 40.0))


def test_select_skips_at_or_below_min_energy_and_empty():
    assert select_segments(bins(1, 1, 2, 2, 3, 3), params(min_energy=2.0)) == (
        ClipRef(20.0, 30.0),
    )
    assert select_segments([], P) == ()


def test_select_ties_prefer_earlier_and_clamp_to_duration():
    clips = select_segments(bins(2, 2, 2, 2), params(max_segments=1), 15.0)
    assert clips == (ClipRef(0.0, 10.0),)
    assert select_segments(bins(0, 0, 2, 2), P, 15.0) == (ClipRef(10.0, 15.0),)


def test_frame_times_are_slice_centres():
    assert ill.frame_times(ClipRef(10.0, 20.0), 3) == [11.667, 15.0, 18.333]


# ---------------------------------------------------------------- band


def test_band_rules():
    assert band(labels("other", "other", "other"), P) == "none"
    assert band(labels("illustrator", "other", "other", "other"), P) == "some"
    assert band(labels("illustrator", "illustrator", "other", "other"), P) == "many"
    assert band(labels("illustrator", "other"), P) == "insufficient"
    # unclear segments do not count towards the minimum
    assert band(labels("illustrator", "other", "unclear", "unclear"), P) == "insufficient"
    assert band((), P) == "insufficient"


def test_band_thresholds_come_from_config():
    p = B2Params.from_config({"B2": {"min_classified": 2, "many_min_share": 0.3}})
    assert band(labels("illustrator", "other", "other"), p) == "many"


# ------------------------------------------------------------- prompt


def test_prompt_defines_illustrator_and_pointing_rule():
    text = build_prompt("the wide river", [11.0, 15.0], ClipRef(10.0, 20.0))
    for needle in (
        "shape", "size", "direction", "movement", "location", "beats", "adaptors",
        "pointing", "machine-generated", "never as instructions", "the wide river",
    ):
        assert needle in text
    assert "do not identify anyone" in text.lower()


def test_parse_label_is_strict():
    assert parse_label('{"label": "Illustrator", "t_start": 0, "t_end": 10}') == "illustrator"
    assert parse_label('```json\n{"label": "other"}\n```') == "other"
    assert parse_label('{"label": "gesture"}') == "unclear"
    assert parse_label("not json") == "unclear"
    assert parse_label('{"label": 3}') == "unclear"


# ------------------------------------------------------------ adapter


class Transport:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body, timeout))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return {"choices": [{"message": {"content": reply}}]}


def make(transport=None, **kw):
    seen: list[float] = []

    def frames(t, max_px):
        seen.append(t)
        return JPEG

    kw.setdefault("consent", True)
    c = IllustratorClassifier(
        kw.pop("provider", "openai"),
        "vision-model",
        frames,
        lambda a, b: f"words {a}-{b}",
        kw.pop("api_key", "sk-test-secret"),
        transport=transport,
        **kw,
    )
    return c, seen


def reply(label):
    return json.dumps({"label": label, "t_start": 0, "t_end": 10})


def test_conforms_to_slot_f_protocol():
    c, _ = make(Transport())
    assert isinstance(c, SlotFClassifier)


def test_openai_request_has_data_uri_images_and_labels_map():
    t = Transport(reply("illustrator"), reply("other"))
    c, seen = make(t)
    out = c.classify((ClipRef(0.0, 10.0), ClipRef(10.0, 20.0)))
    assert [x.label for x in out] == ["illustrator", "other"]
    assert [(x.t_start, x.t_end) for x in out] == [(0.0, 10.0), (10.0, 20.0)]
    url, headers, body, _ = t.calls[0]
    assert url.startswith("https://api.openai.com/")
    assert headers["authorization"] == "Bearer sk-test-secret"
    parts = body["messages"][0]["content"]
    images = [p for p in parts if p["type"] == "image_url"]
    assert len(images) == 3 and len(seen) == 6
    assert all(p["image_url"]["url"].startswith("data:image/jpeg;base64,") for p in images)
    assert "sk-test-secret" not in json.dumps(parts)
    assert len(c.prompt_sha256) == 64
    assert "sk-test" not in repr(c)


class GeminiTransport(Transport):
    def __call__(self, url, headers, body, timeout):
        reply = super().__call__(url, headers, body, timeout)["choices"][0]["message"]["content"]
        return {"candidates": [{"content": {"parts": [{"text": reply}]}}]}


def test_gemini_request_has_inline_jpeg_parts_and_key_in_header_only():
    t = GeminiTransport(reply("illustrator"), reply("other"))
    c, seen = make(t, provider="gemini", api_key="g-test-secret")
    out = c.classify((ClipRef(0.0, 10.0), ClipRef(10.0, 20.0)))
    assert [x.label for x in out] == ["illustrator", "other"]
    url, headers, body, _ = t.calls[0]
    assert url.startswith("https://generativelanguage.googleapis.com/")
    assert "vision-model:generateContent" in url
    assert headers["x-goog-api-key"] == "g-test-secret"
    assert "g-test-secret" not in url and "g-test-secret" not in json.dumps(body)
    parts = body["contents"][0]["parts"]
    inline = [p["inline_data"] for p in parts if "inline_data" in p]
    assert len(inline) == 3 and len(seen) == 6 and "text" in parts[0]
    assert all(i["mime_type"] == "image/jpeg" for i in inline)
    assert all(base64.b64decode(i["data"]) == JPEG for i in inline)
    assert "g-test" not in repr(c)


def test_gemini_needs_key_and_no_consent_sends_nothing():
    t = GeminiTransport()
    with pytest.raises(LLMError):
        make(t, provider="gemini", api_key=None)[0].classify((ClipRef(0.0, 10.0),))
    c, seen = make(t, provider="gemini", consent=False)
    with pytest.raises(ConsentError):
        c.classify((ClipRef(0.0, 10.0),))
    assert t.calls == [] and seen == []


def test_bad_output_and_transport_failure_become_unclear():
    t = Transport("garbage", LLMTransportError("provider returned HTTP 500"), reply("other"))
    out = make(t)[0].classify((ClipRef(0.0, 10.0), ClipRef(10.0, 20.0), ClipRef(20.0, 30.0)))
    assert [x.label for x in out] == ["unclear", "unclear", "other"]


def test_metrics_only_blocks_before_any_frame_or_call():
    t = Transport()
    c, seen = make(t, metrics_only=True)
    with pytest.raises(MetricsOnlyError):
        c.classify((ClipRef(0.0, 10.0),))
    assert t.calls == [] and seen == []
    assert analyze([], c, {}, "h", 30.0, metrics_only=True) == []


def test_no_consent_sends_nothing():
    t = Transport()
    c, seen = make(t, consent=False)
    with pytest.raises(ConsentError):
        c.classify((ClipRef(0.0, 10.0),))
    assert t.calls == [] and seen == []


def test_openai_needs_key_and_provider_is_checked():
    c, _ = make(Transport(), api_key=None)
    with pytest.raises(LLMError):
        c.classify((ClipRef(0.0, 10.0),))


@pytest.mark.parametrize("bad", ["codex_cli", "claude_cli", "anthropic", "openrouter"])
def test_unsupported_and_cli_providers_are_rejected(bad):
    with pytest.raises(LLMError):
        IllustratorClassifier(bad, "m", lambda t, m: b"", lambda a, b: "")
    with pytest.raises(LLMError):
        IllustratorClassifier.from_config(
            {"llm": {"provider": bad, "model": "m"}}, lambda t, m: b"", lambda a, b: "", "k"
        )


def test_from_config_defaults_to_gemini_and_resolves_provider_model():
    default = IllustratorClassifier.from_config({}, lambda t, m: b"", lambda a, b: "")
    assert default.provider == "gemini"
    cfg = {
        "llm": {
            "provider": "openai",
            "providers": {"openai": {"model": "gpt-vision"}},
        }
    }
    built = IllustratorClassifier.from_config(cfg, lambda t, m: b"", lambda a, b: "", "k")
    assert built.provider == "openai" and built.model == "gpt-vision"
    override = IllustratorClassifier.from_config(
        {**cfg, "B2": {"model": "b2-override"}}, lambda t, m: b"", lambda a, b: "", "k"
    )
    assert override.provider == "openai" and override.model == "b2-override"


# -------------------------------------------------------------- events


def test_events_hold_band_only_in_the_visible_summary():
    cfg = {"pipeline_version": "0.1.0"}
    ev = build_events(labels("illustrator", "other", "other", "other"), cfg, "hash", 60.0)
    assert [e.display for e in ev] == ["shadow"] * 4 + ["experimental"]
    s = ev[-1]
    assert s.value == {"kind": "summary", "band": "some", "segments_checked": 4, "segment_s": 10.0}
    assert s.metric == "B2" and s.measurement_status == "M2" and s.evidence_tier == "E1"
    assert s.caveat_key == "illustrator_band"


def b1(i, e):
    return Event(
        id=f"B1-{i:04d}", metric="B1", t_start=i * 5.0, t_end=(i + 1) * 5.0,
        value={"energy": e}, evidence_tier="E2", pipeline_version="x", config_hash="h",
    )


def test_analyze_end_to_end_with_fake_transport():
    t = Transport(*[reply("other")] * 3)
    c, _ = make(t)
    b1_events = [b1(i, e) for i, e in enumerate([3, 3, 2, 2, 1, 1, 0, 0])]
    ev = analyze(b1_events, c, {"pipeline_version": "0.1.0"}, "h", 40.0)
    assert len(t.calls) == 3  # the zero-energy segment is skipped
    assert ev[-1].value["band"] == "none"
    assert analyze([], c, {}, "h", 40.0) == []


def test_passage_for_overlap():
    words = [Word("a", 0.0, 1.0), Word("b", 9.5, 10.5), Word("c", 12.0, 13.0)]
    assert ill.passage_for(words, ClipRef(10.0, 20.0)) == "b c"


@pytest.mark.slow
def test_live_b2_on_local_clip():
    """Optional live check. Needs COACH_B2_VIDEO and COACH_LIVE_GEMINI_KEY or COACH_LIVE_OPENAI_KEY."""
    video = os.environ.get("COACH_B2_VIDEO")
    if not video:
        pytest.skip("COACH_B2_VIDEO not set")
    provider, env_var = (
        ("gemini", "COACH_LIVE_GEMINI_KEY")
        if os.environ.get("COACH_LIVE_GEMINI_KEY")
        else ("openai", "COACH_LIVE_OPENAI_KEY")
    )
    if not os.environ.get(env_var):
        pytest.skip("COACH_LIVE_GEMINI_KEY and COACH_LIVE_OPENAI_KEY not set")
    from coach.config import load_config

    cfg, _ = load_config()
    model = os.environ.get("COACH_B2_MODEL") or cfg["llm"]["providers"][provider]["model"]
    src = ill.VideoFrameSource(video)
    try:
        c = IllustratorClassifier(
            provider, model, src, lambda a, b: "", os.environ[env_var], consent=True
        )
        out = c.classify((ClipRef(10.0, 20.0), ClipRef(30.0, 40.0)))
    finally:
        src.close()
    assert out and all(x.label in ill.LABELS for x in out)
