"""Compute allocation (OPT-1) and run metering (RUN-T / RUN-H). See ``plan`` and ``meter``."""

from coach.compute.hardware import Hardware, describe_device, detect_hardware
from coach.compute.meter import RunMeter, ai_step, outcome_category
from coach.compute.plan import (
    ComputePlan,
    ComputeSettings,
    default_settings,
    fallback_text,
    normalise,
    recommend_hint,
    resolve,
    slot_label,
)

__all__ = [
    "ComputePlan",
    "ComputeSettings",
    "Hardware",
    "RunMeter",
    "ai_step",
    "default_settings",
    "describe_device",
    "detect_hardware",
    "fallback_text",
    "normalise",
    "outcome_category",
    "recommend_hint",
    "resolve",
    "slot_label",
]
