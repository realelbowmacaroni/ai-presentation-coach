"""Analyzer registry: slot name -> ``module:attribute`` of the adapter class.

Entries are import strings so that listing the registry never imports a model
library. ``load`` imports one adapter on demand.
"""

from __future__ import annotations

import importlib
from typing import Any

REGISTRY: dict[str, str] = {
    "slot0_demux": "coach.analyzers.slot0_media:FFmpegDemuxer",
    "slot_ab_asr": "coach.analyzers.asr_local:LocalVerbatimASR",
    "slot_c_pitch": "coach.analyzers.pitch:ParselmouthProsody",
    "slot_d_pose": "coach.analyzers.pose_frames:FramePose",
    "slot_d_landmarker": "coach.analyzers.gesture:MediaPipeLandmarker",
    "slot_e1_slides": "coach.analyzers.slides_pdf:PdfSlides",
    "slot_e2_sync": "coach.analyzers.slides_pdf:TypedTimeSync",
    "slot_g_llm": "coach.analyzers.llm_byok:ByokLLM",
}

# Pure-function analyzers (no model) that build events from slot outputs.
EVENT_BUILDERS: dict[str, str] = {
    "S1": "coach.analyzers.speech_timing:pace_events",
    "S2": "coach.analyzers.speech_timing:pause_events",
    "S3": "coach.analyzers.fillers:detect_fillers",
    "S4": "coach.analyzers.pitch:pitch_events",
    "B1": "coach.analyzers.gesture:build_events",
    "framing_gate": "coach.analyzers.framing_gate:evaluate",
}


def load(name: str) -> Any:
    """Import and return the registered adapter class or builder function."""
    target = REGISTRY.get(name) or EVENT_BUILDERS.get(name)
    if target is None:
        raise KeyError(name)
    module, attr = target.split(":")
    return getattr(importlib.import_module(module), attr)
