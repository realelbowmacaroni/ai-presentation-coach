import pytest

from coach.gating.firewall import FirewallError, project_for_ui
from coach.schemas import AI_TAG, Event, SessionRecord, ShadowRating


def ev(metric="S1", status="M2", display="measured", value=None, shadows=()):
    return Event(
        id=f"{metric}-1", metric=metric, t_start=0, t_end=1, evidence_tier="E4",
        measurement_status=status, display=display, value=value or {},
        pipeline_version="0.1.0", config_hash="h", shadow_ratings=list(shadows),
    )


def record(events=(), shadows=()):
    return SessionRecord(
        session_id="s1", pipeline_version="0.1.0", config_hash="h", talk_type="deck",
        context="Class", events=list(events), shadow_ratings=list(shadows),
    )


def test_strips_shadow_ratings():
    sr = ShadowRating(area="introduction", score=3)
    out = project_for_ui(record([ev(shadows=[sr]), ev("L1", display="shadow")], [sr]))
    assert all(e.shadow_ratings == [] for e in out.events)
    assert "shadow_ratings" not in out.model_dump() or not out.model_dump().get("shadow_ratings")
    assert [e.metric for e in out.events] == ["S1"]


def test_strips_m3_events():
    out = project_for_ui(record([ev("S3", "M3", "experimental"), ev("S1")]))
    assert [e.metric for e in out.events] == ["S1"]


def test_strips_hidden_b4():
    out = project_for_ui(record([ev("B4", display="shadow"), ev("B4"), ev("B1")]))
    assert [e.metric for e in out.events] == ["B1"]


def test_strips_d4_arrays():
    d2 = ev("D2", value={"overlap_share": 0.2, "d4_sync": [0.1, 0.2], "D4_drift": [1]})
    out = project_for_ui(record([d2, ev("D4", value={"d4_sync": [1]})]))
    assert [e.metric for e in out.events] == ["D2"]
    assert out.events[0].value == {"overlap_share": 0.2}


def test_overall_score_always_null():
    d = record([ev()]).model_dump()
    assert project_for_ui(d).overall_score is None
    d["overall_score"] = 7
    with pytest.raises(FirewallError):
        project_for_ui(d)


def test_manifest_always_attached():
    assert project_for_ui(record()).what_we_did_not_assess
    assert project_for_ui(record(), manifest=["x"]).what_we_did_not_assess == ["x"]
    d = record().model_dump() | {"what_we_did_not_assess": ["y"]}
    assert project_for_ui(d).what_we_did_not_assess == ["y"]


def test_observations_need_ai_tag():
    obs = {"area": "introduction", "text": "t", "t_start": 0, "t_end": 1, "quote": "q"}
    d = record().model_dump() | {"observations": [obs], "ai_tag": AI_TAG}
    out = project_for_ui(d)
    assert out.ai_tag == AI_TAG and len(out.observations) == 1
    with pytest.raises(FirewallError):
        project_for_ui(record().model_dump() | {"observations": [obs]})


def test_unknown_shape_fails_closed():
    with pytest.raises(FirewallError):
        project_for_ui({"foo": 1})
    with pytest.raises(FirewallError):
        project_for_ui(record().model_dump() | {"surprise": 1})
    with pytest.raises(FirewallError):
        project_for_ui("nope")  # type: ignore[arg-type]
    with pytest.raises(FirewallError):
        project_for_ui(None)  # type: ignore[arg-type]


def test_checklist_passes_through_with_ai_tag_and_shadow_still_stripped():
    sr = ShadowRating(area="introduction", score=3)
    item = {"criterion": "States the goal early", "met": True, "claim_timestamps": [4.0]}
    d = record([ev(shadows=[sr]), ev("S3", status="M3"), ev("B4"), ev("L1", display="shadow")], [sr])
    d = d.model_dump() | {"checklist": [item], "ai_tag": AI_TAG}
    out = project_for_ui(d)
    assert [c.criterion for c in out.checklist] == ["States the goal early"]
    assert out.ai_tag == AI_TAG and out.overall_score is None
    assert [e.metric for e in out.events] == ["S1"]
    assert all(e.shadow_ratings == [] for e in out.events)


def test_checklist_without_ai_tag_fails_closed():
    item = {"criterion": "c", "met": False}
    with pytest.raises(FirewallError):
        project_for_ui(record().model_dump() | {"checklist": [item]})


def test_invalid_checklist_item_fails_closed():
    with pytest.raises(FirewallError):
        project_for_ui(record().model_dump() | {"checklist": [{"met": True}], "ai_tag": AI_TAG})


LLM_RUN = {"provider": "gemini", "model": "m-1", "prompt_version": "obs-0.1"}


def test_llm_run_passes_through_as_string_map():
    out = project_for_ui(record().model_dump() | {"llm": LLM_RUN})
    assert out.llm == LLM_RUN
    assert project_for_ui(record().model_dump()).llm is None


@pytest.mark.parametrize(
    "bad",
    [
        {"provider": "", "model": "m", "prompt_version": "v"},
        {"provider": "gemini", "model": "m"},
        {**LLM_RUN, "api_key": "x"},
        {**LLM_RUN, "model": 3},
        {**LLM_RUN, "model": "m" * 500},
        ["gemini"],
    ],
)
def test_bad_llm_run_fails_closed(bad):
    with pytest.raises(FirewallError):
        project_for_ui(record().model_dump() | {"llm": bad})
