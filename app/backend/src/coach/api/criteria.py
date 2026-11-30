"""Criteria draft route: the user's goal becomes yes/no criteria to edit and approve.

Drafting goes through Slot G only. Metrics-Only mode and a missing Slot G return an
"unavailable" answer without sending anything anywhere. Nothing is scored or stored.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from coach.config import load_config
from coach.slots import CriteriaDraftRequest, SlotGLLM

LLMFactory = Callable[[dict[str, Any]], SlotGLLM | None]

router = APIRouter()


class DraftBody(BaseModel):
    goal: str
    metrics_only: bool = False


def default_llm_factory(config: dict[str, Any]) -> SlotGLLM | None:
    """Real Slot G adapter, imported late so tests need no providers."""
    from coach import pipeline

    return pipeline.build_llm(config, metrics_only=False)


def _unavailable(cfg: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "message": cfg["unavailable_copy"],
        "criteria": [],
        "ai_tag": cfg["ai_tag"],
    }


def _clean(items: Any, max_items: int, max_chars: int) -> list[str]:
    out: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if text and len(text) <= max_chars:
            out.append(text)
    return out[:max_items]


@router.post("/criteria/draft")
def draft(request: Request, body: DraftBody) -> dict[str, Any]:
    config = load_config()[0]
    cfg = config["criteria"]
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(422, "Enter a goal or rubric first.")
    if len(goal) > int(config["intake"]["goal_max_chars"]):
        raise HTTPException(422, "The goal or rubric is too long.")
    saved = getattr(request.app.state, "settings_state", None)
    if body.metrics_only or bool(getattr(saved, "metrics_only", False)):
        return _unavailable(cfg, "metrics_only")
    max_items = int(cfg["max_items"])
    max_chars = int(cfg["max_chars_per_item"])
    factory: LLMFactory = getattr(request.app.state, "llm_factory", None) or default_llm_factory
    try:
        llm = factory(config)
        if llm is None:
            return _unavailable(cfg, "no_llm")
        result = llm.draft_criteria(CriteriaDraftRequest(goal, max_items, max_chars))
        criteria = _clean(result.criteria, max_items, max_chars)
        version = result.prompt_version
    except Exception:  # noqa: BLE001  never echo provider details
        return _unavailable(cfg, "failed")
    return {
        "available": True,
        "criteria": criteria,
        "ai_tag": cfg["ai_tag"],
        "prompt_version": version,
    }
