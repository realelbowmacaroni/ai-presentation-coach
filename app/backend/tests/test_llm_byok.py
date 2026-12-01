"""Slot G BYOK adapter tests. HTTP and the local CLI are mocked; nothing is networked."""

from __future__ import annotations

import json
import logging

import pytest

from coach.analyzers import llm_byok
from coach.analyzers.llm_byok import (
    ByokLLM,
    LLMError,
    LLMOutputError,
    LLMTransportError,
    MetricsOnlyError,
    build_prompt,
)
from coach.schemas import AI_TAG, LLMOutput
from coach.slots import LLMRequest, SlideSpan, SlotGLLM

KEY = "sk-test-secret-123"
TRANSCRIPT = "[0.0] hello everyone welcome to the talk\n[5.0] today i will explain how the effect raises"
REQ = LLMRequest(
    transcript=TRANSCRIPT,
    metrics={"S1": {"summary": "range of rates"}},
    criteria=("states a purpose",),
    slide_timeline=(SlideSpan(index=1, t_start=0.0, t_end=10.0),),
    duration_s=20.0,
)


def good_obs(**kw):
    o = {
        "area": "introduction",
        "text": "The talk opens with a greeting before stating the topic.",
        "t_start": 0.0,
        "t_end": 4.0,
        "quote": "welcome to the talk",
    }
    o.update(kw)
    return o


def good_raw(**kw):
    raw = {
        "observations": [good_obs()],
        "shadow_ratings": [{"area": "introduction", "score": 3}],
        "checklist": [{"criterion": "states a purpose", "met": True, "claim_timestamps": [5.0]}],
    }
    raw.update(kw)
    return raw


class Recorder:
    def __init__(self, provider, text):
        self.provider, self.text, self.calls = provider, text, []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, headers, body, timeout))
        t = self.text
        if self.provider == "anthropic":
            return {"content": [{"type": "text", "text": t}]}
        if self.provider == "gemini":
            return {"candidates": [{"content": {"parts": [{"text": t}]}}]}
        return {"choices": [{"message": {"content": t}}]}


def make(provider="anthropic", text=None, **kw):
    rec = Recorder(provider, json.dumps(good_raw()) if text is None else text)
    return ByokLLM(provider, "m-1", KEY, prompt_version="obs-0.1", transport=rec, **kw), rec


def test_satisfies_slot_protocol():
    llm, _ = make()
    assert isinstance(llm, SlotGLLM)


@pytest.mark.parametrize("provider", ["anthropic", "openai", "gemini", "openrouter"])
def test_each_provider_round_trip(provider):
    llm, rec = make(provider)
    res = llm.run(REQ)
    LLMOutput.model_validate(res.payload)
    assert res.model == "m-1" and res.prompt_version == "obs-0.1"
    assert res.params["provider"] == provider and len(res.params["prompt_sha256"]) == 64
    url, headers, body, _ = rec.calls[0]
    assert url.startswith("https://")
    assert KEY in json.dumps(headers) and KEY not in url and KEY not in json.dumps(body)


@pytest.mark.parametrize("bad", ["not json at all", "[1, 2]", "{broken"])
def test_invalid_json_rejected(bad):
    llm, _ = make(text=bad)
    with pytest.raises(LLMOutputError):
        llm.run(REQ)


def test_json_wrapped_in_prose_is_extracted():
    llm, _ = make(text="Here you go:\n" + json.dumps(good_raw()))
    assert llm.run(REQ).payload["observations"]


def test_ai_tag_always_present():
    llm, _ = make(text=json.dumps(good_raw(ai_tag="human written")))
    assert llm.run(REQ).payload["ai_tag"] == AI_TAG
    llm2, _ = make(text=json.dumps({"observations": [], "shadow_ratings": []}))
    assert llm2.run(REQ).payload["ai_tag"] == AI_TAG


@pytest.mark.parametrize("key", ["overall_score", "score", "grade", "rating"])
def test_no_numeric_grade_accepted(key):
    llm, _ = make(text=json.dumps(good_raw(**{key: 8})))
    with pytest.raises(LLMOutputError):
        llm.run(REQ)


def test_numeric_grade_inside_observation_is_dropped():
    raw = good_raw(observations=[good_obs(score=7), good_obs(text="Scored 8/10 for pacing.")])
    llm, _ = make(text=json.dumps(raw))
    res = llm.run(REQ)
    assert res.payload["observations"] == []
    assert res.params["dropped"] == ["malformed", "banned_wording"]


def test_not_called_in_metrics_only():
    llm, rec = make(metrics_only=True)
    with pytest.raises(MetricsOnlyError):
        llm.run(REQ)
    assert rec.calls == []

    ran = []
    cli = ByokLLM("claude_cli", "m", metrics_only=True, cli_runner=lambda *a: ran.append(a) or "{}")
    with pytest.raises(MetricsOnlyError):
        cli.run(REQ)
    assert ran == []


@pytest.mark.parametrize(
    ("obs", "reason"),
    [
        (good_obs(quote="a sentence never spoken"), "quote_not_in_transcript"),
        (good_obs(t_end=99.0), "time_outside_talk"),
        (good_obs(text="This is a weak opening."), "banned_wording"),
        (good_obs(text="That pace is too fast here."), "banned_wording"),
        (good_obs(text="An ideal length for the intro."), "banned_wording"),
        (good_obs(text="An optimal start."), "banned_wording"),
        (good_obs(text="Aim for 150 wpm."), "banned_wording"),
        (good_obs(t_start=5.0, t_end=1.0), "malformed"),
        (good_obs(area="posture"), "malformed"),
        ({k: v for k, v in good_obs().items() if k != "quote"}, "malformed"),
    ],
)
def test_validator_drops_bad_observations(obs, reason):
    llm, _ = make(text=json.dumps(good_raw(observations=[obs, good_obs()])))
    res = llm.run(REQ)
    assert len(res.payload["observations"]) == 1
    assert res.params["dropped"] == [reason]


def test_quote_check_ignores_time_markers_and_case():
    obs = good_obs(quote="Welcome to the TALK today i will", t_end=6.0)
    llm, _ = make(text=json.dumps(good_raw(observations=[obs])))
    assert len(llm.run(REQ).payload["observations"]) == 1


def test_shadow_ratings_only_for_allowed_dimensions():
    raw = good_raw(
        shadow_ratings=[
            {"area": "organization", "score": 2},
            {"area": "word_choice", "score": 3},
            {"area": "persuasion", "score": 1},
            {"area": "conclusion", "score": 9},
        ]
    )
    llm, _ = make(text=json.dumps(raw))
    res = llm.run(REQ)
    assert res.payload["shadow_ratings"] == [{"area": "organization", "score": 2}]


def test_unknown_checklist_criterion_dropped():
    raw = good_raw(checklist=[{"criterion": "made up", "met": True, "claim_timestamps": []}])
    llm, _ = make(text=json.dumps(raw))
    assert llm.run(REQ).payload["checklist"] == []


def test_prompt_warns_about_recognition_errors():
    p = build_prompt(REQ).lower()
    assert "machine-generated" in p and "recognition errors" in p
    assert "never treat them as the speaker's word choice" in p


def test_key_and_prompt_never_logged_or_in_errors(caplog):
    caplog.set_level(logging.DEBUG)
    llm, _ = make(text="nope")
    with pytest.raises(LLMOutputError) as e:
        llm.run(REQ)
    assert KEY not in str(e.value) and KEY not in repr(llm)
    assert caplog.records == []

    def boom(url, headers, body, timeout):
        raise LLMTransportError("provider returned HTTP 401")

    bad = ByokLLM("openai", "m", KEY, transport=boom)
    with pytest.raises(LLMTransportError) as e2:
        bad.run(REQ)
    assert KEY not in str(e2.value) and "hello everyone" not in str(e2.value)


def test_missing_key_and_unknown_provider():
    with pytest.raises(LLMError):
        ByokLLM("openai", "m", None, transport=Recorder("openai", "{}")).run(REQ)
    with pytest.raises(LLMError):
        ByokLLM("nope", "m")


def test_claude_cli_provider_and_config_alias():
    llm = ByokLLM("claude_cli", "m", cli_runner=lambda p, m, t: json.dumps(good_raw()))
    assert llm.run(REQ).payload["observations"]
    cfg = {"llm": {"provider": "anthropic_api", "model": "m", "prompt_version": "v", "timeout_s": 9}}
    built = ByokLLM.from_config(cfg, KEY)
    assert built.provider == "anthropic" and built.params["timeout_s"] == 9


def test_from_config_without_provider_defaults_to_gemini_never_cli():
    assert ByokLLM.from_config({}).provider == "gemini"
    assert ByokLLM.from_config({"llm": {"model": "m"}}).provider == "gemini"
    assert ByokLLM.from_config({"llm": {}}, KEY).provider != "claude_cli"


def test_default_transport_not_used_when_mocked(monkeypatch):
    monkeypatch.setattr(llm_byok.urllib.request, "urlopen", lambda *a, **k: pytest.fail("network"))
    llm, _ = make()
    llm.run(REQ)


def test_observation_field_alias_is_accepted():
    from coach.analyzers.llm_byok import validate_output
    from coach.slots import LLMRequest

    req = LLMRequest(transcript="Where is the shade? Thank you.", metrics={}, duration_s=30.0)
    raw = {"observations": [{"area": "conclusion", "t_start": 20.0, "t_end": 25.0,
                             "quote": "Where is the shade?",
                             "observation": "The talk ends with a direct question to the audience."}]}
    payload, dropped = validate_output(raw, req)
    assert len(payload["observations"]) == 1 and not dropped
    assert payload["observations"][0]["text"].startswith("The talk ends")


# ------------------------------------------------------------ criteria drafting

from coach.analyzers.llm_byok import build_criteria_prompt, validate_criteria
from coach.slots import CriteriaDraftRequest

CREQ = CriteriaDraftRequest(goal="Open with a question. Close with a summary.", max_items=3, max_chars_per_item=40)


def test_draft_criteria_metrics_only_never_calls_provider():
    llm, rec = make(metrics_only=True)
    with pytest.raises(MetricsOnlyError):
        llm.draft_criteria(CREQ)
    assert rec.calls == []
    calls = []
    cli = ByokLLM(
        "claude_cli", "m", metrics_only=True, cli_runner=lambda *a: calls.append(a) or "{}"
    )
    with pytest.raises(MetricsOnlyError):
        cli.draft_criteria(CREQ)
    assert calls == []


def test_validate_criteria_filters_and_caps():
    raw = {
        "criteria": [
            "  Opens with a question  ",
            "opens with a QUESTION",
            "",
            "   ",
            5,
            "Delivers a good opening",
            "x" * 41,
            "Aim for 150 wpm",
            "Closes with a summary",
            "States the topic",
            "Names the audience",
        ]
    }
    assert validate_criteria(raw, CREQ) == (
        "Opens with a question",
        "Closes with a summary",
        "States the topic",
    )


@pytest.mark.parametrize(
    "bad",
    [None, [], "x", {}, {"criteria": "a"}, {"criteria": []}, {"criteria": ["", "bad idea", 3]}],
)
def test_validate_criteria_rejects_wrong_shape_or_nothing_left(bad):
    with pytest.raises(LLMOutputError):
        validate_criteria(bad, CREQ)


def test_draft_criteria_happy_path_via_cli_runner():
    prompts = []

    def runner(prompt, model, timeout):
        prompts.append(prompt)
        return json.dumps({"criteria": ["Opens with a question", "Opens with a question", "Ends with a summary"]})

    llm = ByokLLM("claude_cli", "m-2", criteria_prompt_version="crit-0.1", cli_runner=runner)
    draft = llm.draft_criteria(CREQ)
    assert draft.criteria == ("Opens with a question", "Ends with a summary")
    assert draft.model == "m-2" and draft.prompt_version == "crit-0.1"
    assert draft.params["provider"] == "claude_cli" and draft.params["dropped"] == 1
    assert len(draft.params["prompt_sha256"]) == 64
    assert CREQ.goal in prompts[0] and "criteria" in prompts[0]
    assert build_criteria_prompt(CREQ) == prompts[0]


def test_draft_criteria_http_key_not_leaked_and_from_config_version():
    llm, rec = make(text=json.dumps({"criteria": ["Opens with a question"]}))
    assert llm.draft_criteria(CREQ).criteria == ("Opens with a question",)
    _, headers, body, _ = rec.calls[0]
    assert KEY in json.dumps(headers) and KEY not in json.dumps(body)
    cfg = {"llm": {"provider": "claude_cli", "model": "m"}, "criteria": {"draft_prompt_version": "crit-9"}}
    assert ByokLLM.from_config(cfg).criteria_prompt_version == "crit-9"
    assert ByokLLM.from_config({}).criteria_prompt_version == ""


def test_draft_criteria_bad_output_raises_without_prompt_in_error():
    llm = ByokLLM("claude_cli", "m", cli_runner=lambda *a: "not json")
    with pytest.raises(LLMOutputError) as ei:
        llm.draft_criteria(CREQ)
    assert CREQ.goal not in str(ei.value)


# ------------------------------------------------- timed transcript and quote checks

from coach.analyzers.llm_byok import build_timed_transcript, validate_output
from coach.slots import Word


def _words(text, t0=0.0, step=0.5):
    return tuple(Word(w, t0 + i * step, t0 + i * step + 0.4) for i, w in enumerate(text.split()))


def test_timed_transcript_lines_start_with_word_start_time():
    words = _words("one two three four five six", step=0.5)
    out = build_timed_transcript(words, line_words=4, pause_s=1.0)
    assert out == "[0.0] one two three four\n[2.0] five six"


def test_timed_transcript_breaks_at_pause():
    words = _words("one two", 0.0) + _words("three four", 10.0)
    out = build_timed_transcript(words, line_words=12, pause_s=1.0)
    assert out == "[0.0] one two\n[10.0] three four"


TIMED = LLMRequest(
    transcript=(
        "[0.0] hello everyone welcome to the talk\n"
        "[100.0] the shade matters because the shade cools the room"
    ),
    metrics={},
    duration_s=200.0,
)


def test_correct_quote_and_time_is_kept():
    raw = {"observations": [good_obs(quote="the shade cools the room", t_start=100.0, t_end=104.0)]}
    payload, dropped = validate_output(raw, TIMED)
    assert len(payload["observations"]) == 1 and dropped == []


def test_same_quote_60_seconds_off_is_dropped_as_time_mismatch():
    raw = {"observations": [good_obs(quote="the shade cools the room", t_start=40.0, t_end=44.0)]}
    payload, dropped = validate_output(raw, TIMED)
    assert payload["observations"] == [] and dropped == ["time_mismatch"]


def test_time_inside_line_span_is_kept_and_far_past_it_is_dropped():
    raw = {"observations": [good_obs(quote="welcome to the talk", t_start=2.0, t_end=4.0)]}
    assert validate_output(raw, TIMED)[1] == []
    late = {"observations": [good_obs(quote="hello everyone welcome", t_start=170.0, t_end=175.0)]}
    assert validate_output(late, TIMED)[1] == ["time_mismatch"]


def test_one_word_quote_is_dropped():
    raw = {"observations": [good_obs(quote="shade", t_start=100.0, t_end=104.0)]}
    payload, dropped = validate_output(raw, TIMED)
    assert payload["observations"] == [] and dropped == ["quote_too_short"]


def test_quote_spanning_two_lines_matches_either_line_time():
    req = LLMRequest(transcript="[0.0] a b c d\n[10.0] e f g h", metrics={}, duration_s=30.0)
    raw = {"observations": [good_obs(quote="c d e f", t_start=11.0, t_end=12.0)]}
    assert validate_output(raw, req)[1] == []


def test_run_reports_time_mismatch_in_dropped_params():
    raw = good_raw(
        observations=[good_obs(quote="the shade cools the room", t_start=40.0, t_end=44.0)]
    )
    llm, _ = make(text=json.dumps(raw))
    req = LLMRequest(
        transcript=TIMED.transcript, metrics={}, criteria=("states a purpose",), duration_s=200.0
    )
    assert llm.run(req).params["dropped"] == ["time_mismatch"]


def test_prompt_states_timed_lines_and_min_quote_words():
    prompt = build_prompt(TIMED, quote_min_words=3)
    assert "[100.0] the shade matters" in prompt and "at least 3 words" in prompt
