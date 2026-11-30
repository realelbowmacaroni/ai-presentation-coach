"""Consent and settings routers.

Key storage is reached through the ``KeyStore`` protocol (the local BYOK store
from 1.B6 plugs in via ``app.state.key_store``). Keys are write-only: reads only
ever return a masked tail.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from coach.config import load_config
from coach.settings.keys import default_provider, llm_provider_entries, provider_label

router = APIRouter()


class KeyStore(Protocol):
    """Keys are per provider. ``get_key`` / ``set_key`` act on the selected provider."""

    def get_key(self) -> str | None: ...

    def set_key(self, key: str | None) -> None: ...

    def selected_provider(self) -> str: ...

    def set_selected_provider(self, provider: str) -> None: ...

    def key_set(self, provider: str) -> bool: ...


class MemoryKeyStore:
    def __init__(self) -> None:
        self._keys: dict[str, str] = {}
        self._selected: str | None = None

    def selected_provider(self) -> str:
        return self._selected or default_provider(load_config()[0])

    def set_selected_provider(self, provider: str) -> None:
        self._selected = provider

    def key_set(self, provider: str) -> bool:
        return provider in self._keys

    def get_key(self) -> str | None:
        return self._keys.get(self.selected_provider())

    def set_key(self, key: str | None) -> None:
        if key:
            self._keys[self.selected_provider()] = key
        else:
            self._keys.pop(self.selected_provider(), None)


class SettingsState:
    def __init__(self) -> None:
        self.keep_media_default = False
        self.metrics_only = False
        self.consents: list[dict[str, Any]] = []


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    metrics_only: bool = False


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keep_media_default: bool
    metrics_only: bool
    api_key: str | None = None  # write-only; empty string clears it
    llm_provider: str | None = None  # id of a keyed provider; saved before api_key


def _state(request: Request) -> SettingsState:
    st = request.app.state
    if not hasattr(st, "settings_state"):
        st.settings_state = SettingsState()
    return st.settings_state


def _keys(request: Request) -> KeyStore:
    st = request.app.state
    if not hasattr(st, "key_store"):
        st.key_store = MemoryKeyStore()
    return st.key_store


def mask_key(key: str | None) -> str | None:
    if not key:
        return None
    return "..." + key[-4:] if len(key) > 8 else "..."


def _view(request: Request) -> dict[str, Any]:
    s = _state(request)
    keys = _keys(request)
    key = keys.get_key()
    entries = llm_provider_entries(load_config()[0])
    return {
        "keep_media_default": s.keep_media_default,
        "metrics_only": s.metrics_only,
        "api_key_set": bool(key),
        "api_key_masked": mask_key(key),
        "llm_provider": keys.selected_provider(),
        "llm_providers": [{**e, "key_set": keys.key_set(e["id"])} for e in entries],
    }


@router.post("/consent")
def post_consent(request: Request, body: ConsentIn) -> dict[str, Any]:
    if not body.version.strip():
        raise HTTPException(422, "Consent version is required.")
    s = _state(request)
    record = {
        "version": body.version,
        "metrics_only": body.metrics_only,
        "recorded_at": datetime.now(UTC).isoformat(),
    }
    s.consents.append(record)
    # #255: consent can only switch Metrics-Only on; turning it off is Settings' job.
    s.metrics_only = s.metrics_only or body.metrics_only
    return record


@router.get("/settings")
def get_settings(request: Request) -> dict[str, Any]:
    return _view(request)


@router.put("/settings")
def put_settings(request: Request, body: SettingsIn) -> dict[str, Any]:
    keys = _keys(request)
    if body.llm_provider is not None and body.llm_provider not in {
        e["id"] for e in llm_provider_entries(load_config()[0])
    }:
        raise HTTPException(422, "Unknown AI provider.")
    s = _state(request)
    s.keep_media_default = body.keep_media_default
    s.metrics_only = body.metrics_only
    if body.llm_provider is not None:
        keys.set_selected_provider(body.llm_provider)
    if body.api_key is not None:
        keys.set_key(body.api_key.strip() or None)
    return _view(request)


_CONSENT_FIELDS = {
    "version": "version",
    "title": "title",
    "acknowledge": "acknowledge",
    "egress": "egress",
    "metrics_only_label": "metricsOnlyLabel",
    "metrics_only_detail": "metricsOnlyDetail",
    "auto_delete": "autoDelete",
    "bans": "bans",
    "no_claims": "noClaims",
}


@router.get("/consent")
def get_consent() -> dict[str, Any]:
    """``copy.consent`` with snake_case keys mapped to the ``ConsentCopy`` camelCase fields."""
    consent = (load_config()[0].get("copy") or {}).get("consent") or {}
    return {camel: consent[snake] for snake, camel in _CONSENT_FIELDS.items() if snake in consent}


@router.get("/ai")
def get_ai(request: Request) -> dict[str, Any]:
    """What the AI does: all wording from ``copy.ai``, with the chosen provider label."""
    config = load_config()[0]
    ai = (config.get("copy") or {}).get("ai") or {}
    keys = _keys(request)
    provider = keys.selected_provider()
    label = provider_label(config, provider) or str(ai.get("provider_fallback", ""))
    return {
        "title": ai.get("title", ""),
        "lines": list(ai.get("lines") or []),
        "provider": provider,
        "provider_label": label,
        "provider_line": str(ai.get("provider_line", "")).format(provider=label),
        "key_set": keys.key_set(provider),
    }
