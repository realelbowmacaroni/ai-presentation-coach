"""Two-axis gating (Diagram 4): Axis 1 evidence tier (E1-E4) x Axis 2 measurement
status (M1-M3). Classifies an event into an output bucket and picks the caveat.

Caveat text is never defined here: it is read from the loaded config. Output
carries wording hints only ("report", "caveat", "your_call"), never a verdict.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from coach.schemas import Event, MeasurementStatus

DEFAULT_STATUS: MeasurementStatus = "M2"

# Output buckets (Diagram 4, Z1-Z5) plus the M3 hard drop.
MEASURED = "measured"
EXPERIMENTAL = "experimental"
AI_ASSISTED = "ai_assisted"
SHADOW = "shadow"
NOT_ASSESSED = "not_assessed"
DROPPED = "dropped"
BUCKETS = (MEASURED, EXPERIMENTAL, AI_ASSISTED, SHADOW, NOT_ASSESSED, DROPPED)

# Wording hints for the report layer.
REPORT = "report"
CAVEAT = "caveat"
YOUR_CALL = "your_call"

_EXPERIMENTAL_METRICS = frozenset({"S3", "D1b", "D2", "B2", "B3", "REV"})
_AI_METRICS = frozenset({"G-CHK", "OBS"})
_SHADOW_METRICS = frozenset({"L1", "B4"})
_EXCLUDED_METRICS = frozenset({"L2", "D3", "D4", "SYN", "REF"})

# Metric id -> config caveat key (used when an event carries no caveat_key).
_CAVEAT_KEYS = {
    "S1": "wpm_no_target",
    "S2": "pause_descriptive",
    "S3": "filler_experimental",
    "S4": "pitch_prosody",
    "B1": "gesture_descriptive",
    "D1": "slide_density",
    "D1a": "slide_density",
    "D1b": "assertion_evidence",
    "D1c": "slide_density",
    "D2": "slide_reading",
    "G-CHK": "ai_label",
    "OBS": "ai_label",
}


@dataclass(frozen=True)
class V1Record:
    """A stored V1 validation pass, bound to the pipeline_version (and device_class, OPT-1)."""

    metric: str
    pipeline_version: str
    passed: bool = True
    device_class: str | None = None


@dataclass(frozen=True)
class GateDecision:
    metric: str
    bucket: str
    status: MeasurementStatus
    evidence_tier: str
    blocked: bool
    caveat_key: str | None
    caveat_text: str | None
    wording: str


def status_for(
    metric: str,
    pipeline_version: str,
    v1_records: Iterable[V1Record] = (),
    *,
    blocked: bool = False,
    device_class: str | None = None,
) -> MeasurementStatus:
    """Axis 2 status. Default M2; M1 only with a passed V1 record for this
    pipeline_version (and matching device_class when either is recorded);
    M3 when the detector is blocked."""
    if blocked:
        return "M3"
    for rec in v1_records:
        if (
            rec.metric == metric
            and rec.pipeline_version == pipeline_version
            and rec.passed
            and rec.device_class == device_class
        ):
            return "M1"
    return DEFAULT_STATUS


def bucket_for(metric: str, evidence_tier: str, status: str, display: str = "measured") -> str:
    if status == "M3":
        return DROPPED
    if metric in _SHADOW_METRICS or display == "shadow":
        return SHADOW
    if metric in _EXCLUDED_METRICS:
        return NOT_ASSESSED
    if metric in _AI_METRICS:
        return AI_ASSISTED
    if metric in _EXPERIMENTAL_METRICS or display == "experimental":
        return EXPERIMENTAL
    return MEASURED


def wording_for(bucket: str, evidence_tier: str) -> str:
    """Hint only. E3/E4 are always framed as the speaker's call."""
    if evidence_tier in ("E3", "E4"):
        return YOUR_CALL
    if bucket == EXPERIMENTAL:
        return CAVEAT
    return REPORT


def caveat_key_for(metric: str, explicit: str | None = None) -> str | None:
    return explicit or _CAVEAT_KEYS.get(metric)


def classify(
    event: Event,
    config: Mapping[str, Any],
    v1_records: Iterable[V1Record] | None = None,
    *,
    device_class: str | None = None,
) -> GateDecision:
    """Classify one event. If ``v1_records`` is given the status is recomputed from
    them (M1 needs a record for the event's pipeline_version and device_class);
    otherwise the event's own status is used."""
    status: MeasurementStatus = event.measurement_status
    if v1_records is not None and status != "M3":
        status = status_for(
            event.metric, event.pipeline_version, v1_records, device_class=device_class
        )
    bucket = bucket_for(event.metric, event.evidence_tier, status, event.display)
    key = caveat_key_for(event.metric, event.caveat_key)
    text = None
    if key and bucket != DROPPED:
        text = (config.get("caveats") or {}).get(key)
    return GateDecision(
        metric=event.metric,
        bucket=bucket,
        status=status,
        evidence_tier=event.evidence_tier,
        blocked=status == "M3",
        caveat_key=key,
        caveat_text=text,
        wording=wording_for(bucket, event.evidence_tier),
    )
