"""UI Projection Firewall (Diagram 6).

``project_for_ui`` turns a stored session into the payload the UI may see. It
strips hidden shadow ratings, M3 events, hidden B4 posture rows and internal D4
sync-helper arrays, forces ``overall_score`` to null and always attaches the
"What We Did Not Assess" manifest. It is a pure function and fails closed: an
unknown payload shape raises ``FirewallError`` instead of passing through.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from coach.schemas import ChecklistItem, Event, Observation, ReportPayload, SessionRecord

HIDDEN_METRICS = frozenset({"B4", "D4", "L1"})
D4_KEY_PREFIX = "d4"
# Ids only, never user-facing copy: used when the caller supplies no manifest.
ALWAYS_EXCLUDED_IDS = ("overall_grade", "emotion_inference", "identity_inference")
_EXTRA_KEYS = ("observations", "checklist", "ai_tag", "llm", "run_meta", "what_we_did_not_assess")
RUN_META_KEYS = (
    "pipeline_version",
    "config_hash",
    "total_seconds",
    "stages",
    "ai_steps",
    "devices",
    "fallbacks",
    "hardware",
)
_AI_STEP_KEYS = ("step", "provider", "model", "attempts", "seconds_per_attempt", "outcome")
_RUN_META_MAX_LEN = 300


def _scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value[:_RUN_META_MAX_LEN]
    return value if value is None or isinstance(value, bool | int | float) else None


def _clean_tree(value: Any, depth: int = 0) -> Any:
    """Plain JSON data only: maps, lists and scalars, bounded in depth. Nothing else passes."""
    if depth > 6:
        return None
    if isinstance(value, Mapping):
        return {str(k)[:60]: _clean_tree(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean_tree(v, depth + 1) for v in value]
    return _scalar(value)


def _run_meta(value: Any) -> dict[str, Any] | None:
    """Run details (RUN-T / RUN-H): only the known blocks, as plain data. Anything else
    fails closed. AI steps keep coarse fields only (no prompt, transcript text or key)."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise FirewallError("run_meta is not a map")
    out = {k: _clean_tree(value[k]) for k in RUN_META_KEYS if k in value}
    if isinstance(out.get("ai_steps"), list):
        out["ai_steps"] = [
            {k: s[k] for k in _AI_STEP_KEYS if k in s}
            for s in out["ai_steps"]
            if isinstance(s, dict)
        ]
    return out

LLM_RUN_KEYS = frozenset({"provider", "model", "prompt_version"})
_LLM_MAX_LEN = 200


def _llm_run(value: Any) -> dict[str, str] | None:
    """Validate the Slot G run record: exactly provider, model and prompt_version,
    each a short non-empty string. Anything else fails closed."""
    if value is None:
        return None
    ok = isinstance(value, Mapping) and set(value) == LLM_RUN_KEYS
    ok = ok and all(
        isinstance(v, str) and v.strip() and len(v) <= _LLM_MAX_LEN for v in value.values()
    )
    if not ok:
        raise FirewallError("llm run record is not a provider/model/prompt_version map")
    return {k: str(value[k]) for k in ("provider", "model", "prompt_version")}


class FirewallError(ValueError):
    """Raised when a payload does not match a known schema (fail closed)."""


def _strip_d4(value: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in value.items() if not str(k).lower().startswith(D4_KEY_PREFIX)}


def _keep(event: Event) -> bool:
    return (
        event.measurement_status != "M3"
        and event.display != "shadow"
        and event.metric not in HIDDEN_METRICS
    )


def _clean(event: Event) -> Event:
    return event.model_copy(update={"shadow_ratings": [], "value": _strip_d4(event.value)})


def project_for_ui(
    payload: SessionRecord | Mapping[str, Any],
    manifest: Sequence[str] | None = None,
) -> ReportPayload:
    """Project a session record (or a dict of its fields, optionally with
    ``observations``, ``checklist``, ``ai_tag``, ``llm`` and ``what_we_did_not_assess``) for the UI."""
    extras: dict[str, Any] = {}
    try:
        if isinstance(payload, SessionRecord):
            record = payload
        elif isinstance(payload, Mapping):
            fields = dict(payload)
            extras = {k: fields.pop(k) for k in _EXTRA_KEYS if k in fields}
            record = SessionRecord.model_validate(fields)
        else:
            raise FirewallError(f"unknown payload type: {type(payload).__name__}")
        observations = [Observation.model_validate(o) for o in extras.get("observations") or []]
        checklist = [ChecklistItem.model_validate(c) for c in extras.get("checklist") or []]
        llm_run = _llm_run(extras.get("llm"))
        run_meta = _run_meta(extras.get("run_meta", getattr(record, "run_meta", None)))
    except ValidationError as exc:
        raise FirewallError("payload does not match the session schema") from exc

    chosen = list(manifest) if manifest else list(extras.get("what_we_did_not_assess") or [])
    if not chosen:
        chosen = list(ALWAYS_EXCLUDED_IDS)
    ai_tag = extras.get("ai_tag") if (observations or checklist) else None
    try:
        return ReportPayload(
            session_id=record.session_id,
            pipeline_version=record.pipeline_version,
            config_hash=record.config_hash,
            talk_type=record.talk_type,
            context=record.context,
            overall_score=None,
            events=[_clean(e) for e in record.events if _keep(e)],
            observations=observations,
            checklist=checklist,
            ai_tag=ai_tag,
            llm=llm_run,
            run_meta=run_meta,
            what_we_did_not_assess=chosen,
        )
    except ValidationError as exc:
        raise FirewallError("projection failed validation") from exc
