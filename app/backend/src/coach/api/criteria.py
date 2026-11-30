"""Criteria routes: the user's goal becomes yes/no criteria to edit and approve.

``POST /criteria/draft`` goes through Slot G only. Metrics-Only mode and a missing Slot G
return an "unavailable" answer without sending anything anywhere.

``POST /criteria/extract`` reads an attached rubric (.txt, .md or .pdf) on this computer
and returns its text for the editable rubric box. The app never saves the file: it is read
 in memory and dropped after extraction. Uploads above the size limit are rejected; the web
 server's own temporary upload buffer is cleared when the request ends. It works in Metrics-Only mode too, because
nothing leaves this computer. Nothing is scored or stored.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import PurePath
from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile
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


def _decode_text(data: bytes) -> str:
    return data.decode("utf-8-sig")


def _read_pdf(data: bytes) -> str:
    import pymupdf  # lazy: optional dependency

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        return "\n".join(page.get_text() for page in doc)
    finally:
        doc.close()


def _pdf_installed() -> bool:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return False
    return True


@router.post("/criteria/extract")
async def extract(file: UploadFile | None = None) -> dict[str, Any]:
    """Return the text of an attached rubric. Local and in memory; nothing is stored.

    The app never saves the file: it is read in memory and dropped after extraction.
    Uploads above the size limit are rejected; the web server's own temporary upload
    buffer is cleared when the request ends.
    """
    config = load_config()[0]
    intake = config["intake"]
    copy = intake["rubric_copy"]
    if file is None:
        raise HTTPException(422, copy["empty"])
    try:
        suffix = PurePath(file.filename or "").suffix.lower()
        if suffix not in {str(s).lower() for s in intake["rubric_types"]}:
            raise HTTPException(422, copy["bad_type"])
        limit = int(intake["rubric_max_bytes"])
        data = await file.read(limit + 1)
        if not data:
            raise HTTPException(422, copy["empty"])
        if len(data) > limit:
            raise HTTPException(422, copy["too_big"])
        if suffix == ".pdf" and not _pdf_installed():
            raise HTTPException(422, copy["pdf_unavailable"])
        try:
            raw = _read_pdf(data) if suffix == ".pdf" else _decode_text(data)
        except Exception:  # noqa: BLE001  never echo library details
            raise HTTPException(422, copy["unreadable"]) from None
        finally:
            del data
    finally:
        await file.close()
    text = raw.strip()
    if not text:
        raise HTTPException(422, copy["no_text"])
    if len(text) > int(intake["goal_max_chars"]):
        raise HTTPException(422, copy["too_long"])
    return {"text": text, "chars": len(text)}
