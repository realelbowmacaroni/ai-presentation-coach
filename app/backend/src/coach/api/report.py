"""Report router: stored session -> UI Projection Firewall -> report payload.

The session source is ``app.state.jobs`` (any object with ``get(session_id)``
returning something with ``status`` and ``result``). The raw result never
leaves this module unprojected.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from coach.config import load_config
from coach.gating.axes import caveat_key_for
from coach.gating.firewall import FirewallError, project_for_ui

router = APIRouter()


def build_report(request: Request, session_id: str) -> dict[str, Any]:
    jobs = getattr(request.app.state, "jobs", None)
    state = jobs.get(session_id) if jobs is not None else None
    if state is None:
        raise HTTPException(404, "No such session.")
    if state.status != "done" or state.result is None:
        raise HTTPException(409, "Report is not ready.")
    try:
        projected = project_for_ui(state.result)
    except FirewallError:
        raise HTTPException(500, "Report could not be projected safely.") from None
    payload = projected.model_dump(
        mode="json", exclude={"events": {"__all__": {"shadow_ratings"}}}
    )
    payload["caveats"] = _caveats_for(payload)
    if payload.get("run_meta"):
        copy = _run_details_copy()
        if copy:
            payload["run_details_copy"] = copy
    if payload.get("checklist"):
        labels = _checklist_labels()
        if labels:
            payload["checklist_labels"] = labels
    return payload


def _run_details_copy() -> dict[str, Any] | None:
    """Words for the Run details panel, from ``run_details`` and ``compute.slots`` in config (D5)."""
    full = load_config()[0]
    cfg = full.get("run_details") or {}
    if not cfg.get("copy"):
        return None
    out = dict(cfg)
    slots = (full.get("compute") or {}).get("slots") or {}
    out["slots"] = {
        sid: str(s.get("label", sid)) for sid, s in slots.items() if isinstance(s, dict)
    }
    return out


def _checklist_labels() -> dict[str, str] | None:
    """Heading and per-item labels for the checklist, from the config.

    Fails closed: returns None unless all three are non-empty strings, so the
    UI then hides the checklist.
    """
    raw = (load_config()[0].get("criteria") or {}).get("result_labels") or {}
    labels = {k: raw.get(k) for k in ("heading", "observed", "not_observed")}
    if all(isinstance(v, str) and v.strip() for v in labels.values()):
        return labels  # type: ignore[return-value]
    return None


def _caveats_for(payload: dict[str, Any]) -> dict[str, str]:
    """Caveat texts (from the thresholds config) for the keys this payload uses.

    Runs on the already-projected payload, so it never sees dropped events.
    """
    keys: set[str] = set()
    for event in payload.get("events") or []:
        key = caveat_key_for(event.get("metric", ""), event.get("caveat_key"))
        if key:
            keys.add(key)
    if payload.get("observations") or payload.get("ai_tag"):
        keys.add("ai_label")
    texts = load_config()[0].get("caveats") or {}
    return {k: texts[k] for k in sorted(keys) if isinstance(texts.get(k), str)}


@router.get("/report/{run_id}")
def get_report(request: Request, run_id: str) -> dict[str, Any]:
    return build_report(request, run_id)


@router.get("/session/{session_id}/json")
def get_session_json(request: Request, session_id: str) -> dict[str, Any]:
    """Path used by the frontend client; same projected payload."""
    return build_report(request, session_id)
