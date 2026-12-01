import pytest
from pydantic import ValidationError

from coach.schemas import (
    AI_TAG,
    Event,
    LLMOutput,
    Observation,
    ReportPayload,
    SessionRecord,
    ShadowRating,
)


def make_event(**kw):
    base = {
        "id": "S1-0001",
        "metric": "S1",
        "t_start": 1.0,
        "t_end": 31.0,
        "value": {"wpm": 150},
        "evidence_tier": "E4",
        "pipeline_version": "0.1.0",
        "config_hash": "sha256:abc",
    }
    base.update(kw)
    return base


def make_session(**kw):
    base = {
        "session_id": "s1",
        "pipeline_version": "0.1.0",
        "config_hash": "sha256:abc",
        "talk_type": "deck",
        "context": "class",
    }
    base.update(kw)
    return base


def make_obs(**kw):
    base = {"area": "introduction", "text": "t", "t_start": 0.0, "t_end": 5.0, "quote": "hello"}
    base.update(kw)
    return base


def test_overall_score_must_be_null():
    assert SessionRecord(**make_session()).overall_score is None
    with pytest.raises(ValidationError):
        SessionRecord(**make_session(overall_score=80))
    with pytest.raises(ValidationError):
        ReportPayload(**make_session(overall_score=3.5, what_we_did_not_assess=["x"]))


def test_event_roundtrip():
    ev = Event(**make_event(shadow_ratings=[{"area": "conclusion", "score": 2}]))
    assert ev.measurement_status == "M2"
    again = Event.model_validate_json(ev.model_dump_json())
    assert again == ev


def test_session_roundtrip():
    s = SessionRecord(**make_session(events=[make_event()]))
    assert SessionRecord.model_validate_json(s.model_dump_json()) == s


def test_m1_requires_validation_flag():
    with pytest.raises(ValidationError):
        Event(**make_event(measurement_status="M1"))
    assert Event(**make_event(measurement_status="M1", v1_passed=True)).v1_passed


def test_event_rejects_bad_values():
    with pytest.raises(ValidationError):
        Event(**make_event(evidence_tier="E5"))
    with pytest.raises(ValidationError):
        Event(**make_event(t_start=10, t_end=5))


def test_llm_payload_requires_ai_tag():
    with pytest.raises(ValidationError):
        LLMOutput(observations=[make_obs()])
    with pytest.raises(ValidationError):
        LLMOutput(ai_tag="AI-written", observations=[make_obs()])
    assert LLMOutput(ai_tag=AI_TAG, observations=[make_obs()]).observations


def test_observation_fields_and_areas():
    with pytest.raises(ValidationError):
        Observation(**make_obs(area="humour"))
    with pytest.raises(ValidationError):
        Observation(**make_obs(quote=""))
    assert Observation(**make_obs(area="word_choice")).area == "word_choice"


def test_shadow_ratings_restricted_areas_and_range():
    for area in ("word_choice", "persuasion"):
        with pytest.raises(ValidationError):
            ShadowRating(area=area, score=2)
    with pytest.raises(ValidationError):
        ShadowRating(area="introduction", score=5)
    with pytest.raises(ValidationError):
        LLMOutput(ai_tag=AI_TAG, shadow_ratings=[{"area": "persuasion", "score": 1}])


def test_report_requires_manifest_and_strips_m3():
    with pytest.raises(ValidationError):
        ReportPayload(**make_session())
    with pytest.raises(ValidationError):
        ReportPayload(
            **make_session(events=[make_event(measurement_status="M3")], what_we_did_not_assess=[])
        )
    ok = ReportPayload(**make_session(what_we_did_not_assess=["posture"]))
    assert ok.overall_score is None


def test_report_observations_need_ai_tag():
    with pytest.raises(ValidationError):
        ReportPayload(**make_session(observations=[make_obs()], what_we_did_not_assess=["x"]))
    ReportPayload(
        **make_session(observations=[make_obs()], ai_tag=AI_TAG, what_we_did_not_assess=["x"])
    )


def test_report_checklist_needs_ai_tag():
    item = {"criterion": "Opens with a question", "met": True, "claim_timestamps": [1.0]}
    with pytest.raises(ValidationError):
        ReportPayload(**make_session(checklist=[item], what_we_did_not_assess=["x"]))
    ok = ReportPayload(**make_session(checklist=[item], ai_tag=AI_TAG, what_we_did_not_assess=["x"]))
    assert ok.overall_score is None
