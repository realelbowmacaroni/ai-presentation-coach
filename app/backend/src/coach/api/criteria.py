"""Criteria routes: the user's goal becomes yes/no criteria to edit and approve.

``POST /criteria/draft`` goes through Slot G only. Metrics-Only mode and a missing Slot G
return an "unavailable" answer (reason: metrics_only, no_key, provider_error or
provider_off) without sending anything anywhere.

``POST /criteria/extract`` reads an attached rubric (.txt, .md or .pdf) on this computer
and returns its text for the editable rubric box. The app never saves the file: it is read
 in memory and dropped after extraction. Uploads above the size limit are rejected; the web
 server's own temporary upload buffer is cleared when the request ends. It works in Metrics-Only mode too, because
nothing leaves this computer. Nothing is scored or stored.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from pathlib import PurePath
from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel

from coach.config import load_config
from coach.slots import CriteriaDraftRequest, SlotGLLM

# A factory returns the adapter, or ``(adapter, reason)`` as ``pipeline.resolve_llm`` does.
LLMFactory = Callable[[dict[str, Any]], SlotGLLM | None | tuple[SlotGLLM | None, str | None]]

router = APIRouter()


class DraftBody(BaseModel):
    goal: str
    metrics_only: bool = False


def default_llm_factory(
    config: dict[str, Any], store: Any = None
) -> tuple[SlotGLLM | None, str | None]:
    """Real Slot G adapter plus the reason when there is none (imported late)."""
    from coach import pipeline

    return pipeline.resolve_llm(config, False, store=store)


def _provider_label(request: Request, config: dict[str, Any]) -> str:
    from coach.settings.keys import default_provider, provider_label

    keys = getattr(request.app.state, "key_store", None)
    provider = None
    with contextlib.suppress(Exception):
        provider = keys.selected_provider()  # type: ignore[union-attr]
    provider = provider or default_provider(config)
    fallback = (((config.get("copy") or {}).get("ai")) or {}).get("provider_fallback", "")
    return provider_label(config, provider) or str(fallback)


def _unavailable(cfg: dict[str, Any], reason: str, label: str = "") -> dict[str, Any]:
    messages = cfg["unavailable_copy"]
    return {
        "available": False,
        "reason": reason,
        "message": str(messages[reason]).format(provider=label),
        "criteria": [],
        "ai_tag": cfg["ai_tag"],
    }


def _draft_config(config: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Copy of the config with the checklist draft's own timeout and retry (``criteria.*``).

    The adapter reads ``llm.timeout_s`` and ``llm.retry``; the draft is a small prompt, so it
    must not inherit the report-notes limits. The shared config object is left untouched.
    """
    llm = dict(config.get("llm") or {})
    llm["timeout_s"] = float(cfg["timeout_s"])
    retry = dict(llm.get("retry") or {})
    retry["attempts"] = 1 + min(max(int(cfg["retry_attempts"]), 0), 1)
    llm["retry"] = retry
    return {**config, "llm": llm}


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
    from coach.api.settings import settings_state

    # The saved switch counts too, including one saved before the app restarted (#317).
    if body.metrics_only or settings_state(request.app.state).metrics_only:
        return _unavailable(cfg, "metrics_only", _provider_label(request, config))
    max_items = int(cfg["max_items"])
    max_chars = int(cfg["max_chars_per_item"])
    factory: LLMFactory | None = getattr(request.app.state, "llm_factory", None)
    label = _provider_label(request, config)
    draft_config = _draft_config(config, cfg)
    try:
        if factory is None:
            backend = getattr(getattr(request.app.state, "key_store", None), "backend", None)
            made = default_llm_factory(draft_config, backend)
        else:
            made = factory(draft_config)
        llm, reason = made if isinstance(made, tuple) else (made, "provider_error")
        if llm is None:
            return _unavailable(cfg, reason or "provider_error", label)
        result = llm.draft_criteria(CriteriaDraftRequest(goal, max_items, max_chars))
        criteria = _clean(result.criteria, max_items, max_chars)
        version = result.prompt_version
    except Exception as exc:  # noqa: BLE001  never echo provider details
        from coach.analyzers.llm_byok import classify_error

        reason = classify_error(exc)
        return _unavailable(cfg, reason if reason in cfg["unavailable_copy"] else "provider_error", label)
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


# ---------------------------------------------------------------- local rubric templates


class TemplateBody(BaseModel):
    name: str
    criteria: list[str] | None = None


def _template_store(request: Request) -> Any:
    from coach.settings.templates import TemplateStore
    from coach.storage.store import user_data_dir

    keys = getattr(request.app.state, "key_store", None)
    return TemplateStore(getattr(keys, "dir", None) or user_data_dir())


def _template_cfg() -> dict[str, Any]:
    return load_config()[0]["criteria"]["templates"]


def _template_error(exc: Any, cfg: dict[str, Any]) -> HTTPException:
    status = 404 if exc.code == "not_found" else 422
    return HTTPException(status, str(cfg["copy"].get(exc.code, exc.code)))


@router.get("/criteria/templates")
def list_templates(request: Request) -> dict[str, Any]:
    cfg = _template_cfg()
    return {
        "templates": _template_store(request).list(),
        "max_templates": int(cfg["max_templates"]),
        "max_name_chars": int(cfg["max_name_chars"]),
        "local_only_note": cfg["local_only_note"],
        "copy": cfg["copy"],
    }


@router.post("/criteria/templates")
def save_template(request: Request, body: TemplateBody) -> dict[str, Any]:
    from coach.settings.templates import TemplateError

    cfg = _template_cfg()
    crit = load_config()[0]["criteria"]
    items = _clean(body.criteria or [], int(crit["max_items"]), int(crit["max_chars_per_item"]))
    try:
        return _template_store(request).save(
            body.name,
            items,
            max_templates=int(cfg["max_templates"]),
            max_name_chars=int(cfg["max_name_chars"]),
        )
    except TemplateError as exc:
        raise _template_error(exc, cfg) from None


@router.patch("/criteria/templates/{template_id}")
def rename_template(request: Request, template_id: str, body: TemplateBody) -> dict[str, Any]:
    from coach.settings.templates import TemplateError

    cfg = _template_cfg()
    try:
        return _template_store(request).rename(
            template_id, body.name, max_name_chars=int(cfg["max_name_chars"])
        )
    except TemplateError as exc:
        raise _template_error(exc, cfg) from None


@router.delete("/criteria/templates/{template_id}")
def delete_template(request: Request, template_id: str) -> dict[str, Any]:
    from coach.settings.templates import TemplateError

    cfg = _template_cfg()
    try:
        _template_store(request).delete(template_id)
    except TemplateError as exc:
        raise _template_error(exc, cfg) from None
    return {"deleted": True}
