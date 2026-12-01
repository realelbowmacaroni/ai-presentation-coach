"""Canonical pydantic schemas: the section 4.3 event and session records, the
section 4.5 LLM output contract and the UI report payload.

Field names follow Diagram 6 in docs/architecture/grading-and-data.md.
Thresholds and caveat copy are never defined here; events refer to caveats by
``caveat_key`` and the text lives in the YAML config.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EvidenceTier = Literal["E1", "E2", "E3", "E4"]
MeasurementStatus = Literal["M1", "M2", "M3"]
DisplaySection = Literal["measured", "experimental", "shadow"]
TalkType = Literal["deck", "voice_only"]

AI_TAG = "AI-written, unvalidated"

OBSERVATION_AREAS = (
    "introduction",
    "organization",
    "conclusion",
    "supporting_materials",
    "audience_adaptation",
    "word_choice",
    "persuasion",
)
SHADOW_AREAS = (
    "introduction",
    "organization",
    "conclusion",
    "supporting_materials",
    "audience_adaptation",
)
ObservationArea = Literal[
    "introduction",
    "organization",
    "conclusion",
    "supporting_materials",
    "audience_adaptation",
    "word_choice",
    "persuasion",
]
ShadowArea = Literal[
    "introduction",
    "organization",
    "conclusion",
    "supporting_materials",
    "audience_adaptation",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShadowRating(_Strict):
    """Hidden 0-4 rating. Stored for offline audits, never rendered."""

    area: ShadowArea
    score: Annotated[int, Field(ge=0, le=4)]


class Event(_Strict):
    """Canonical section 4.3 timestamped event."""

    id: str
    metric: str
    t_start: Annotated[float, Field(ge=0)]
    t_end: Annotated[float, Field(ge=0)]
    value: dict[str, Any] = Field(default_factory=dict)
    evidence_tier: EvidenceTier
    measurement_status: MeasurementStatus = "M2"
    display: DisplaySection = "measured"
    caveat_key: str | None = None
    pipeline_version: str
    config_hash: str
    v1_passed: bool = False
    shadow_ratings: list[ShadowRating] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Event:
        if self.t_end < self.t_start:
            raise ValueError("t_end must be >= t_start")
        if self.measurement_status == "M1" and not self.v1_passed:
            raise ValueError("M1 requires v1_passed=True")
        return self


class SessionRecord(_Strict):
    """Persisted session: run provenance plus the events and shadow ratings."""

    session_id: str
    pipeline_version: str
    config_hash: str
    talk_type: TalkType
    context: str
    overall_score: None = None
    events: list[Event] = Field(default_factory=list)
    shadow_ratings: list[ShadowRating] = Field(default_factory=list)
    # RUN-T / RUN-H: how the software ran (times, devices, hardware use). Never about the speaker.
    run_meta: dict[str, Any] | None = None


class Observation(_Strict):
    """One LLM observation. Ungraded prose with claim timestamps and a quote."""

    area: ObservationArea
    text: str = Field(min_length=1)
    t_start: Annotated[float, Field(ge=0)]
    t_end: Annotated[float, Field(ge=0)]
    quote: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Observation:
        if self.t_end < self.t_start:
            raise ValueError("t_end must be >= t_start")
        return self


class ChecklistItem(_Strict):
    """HITL binary criterion with the claim timestamps that support it."""

    criterion: str = Field(min_length=1)
    met: bool
    claim_timestamps: list[Annotated[float, Field(ge=0)]] = Field(default_factory=list)


class LLMOutput(_Strict):
    """Section 4.5 LLM output contract."""

    ai_tag: str
    observations: list[Observation] = Field(default_factory=list)
    shadow_ratings: list[ShadowRating] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_tag(self) -> LLMOutput:
        if self.ai_tag != AI_TAG:
            raise ValueError(f'ai_tag must be exactly "{AI_TAG}"')
        return self


class ReportPayload(_Strict):
    """UI projection: shadow ratings and M3 events are already stripped."""

    session_id: str
    pipeline_version: str
    config_hash: str
    talk_type: TalkType
    context: str
    overall_score: None = None
    events: list[Event] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    ai_tag: str | None = None
    llm: dict[str, str] | None = None  # {provider, model, prompt_version} of the AI notes
    run_meta: dict[str, Any] | None = None  # RUN-T / RUN-H, sanitised by the firewall
    what_we_did_not_assess: list[str]

    @model_validator(mode="after")
    def _check(self) -> ReportPayload:
        if any(e.measurement_status == "M3" for e in self.events):
            raise ValueError("M3 events must never reach the UI payload")
        if any(e.display == "shadow" for e in self.events):
            raise ValueError("shadow events must never reach the UI payload")
        if self.observations and self.ai_tag != AI_TAG:
            raise ValueError(f'observations require ai_tag "{AI_TAG}"')
        if self.checklist and self.ai_tag != AI_TAG:
            raise ValueError(f'checklist requires ai_tag "{AI_TAG}"')
        return self
