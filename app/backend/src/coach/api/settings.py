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

from coach.settings.keys import LLM_CHOICES

router = APIRouter()


class KeyStore(Protocol):
    def get_key(self) -> str | None: ...

    def set_key(self, key: str | None) -> None: ...

    # Optional: stores that remember which AI provider the key is for.
    def get_provider(self) -> str | None: ...

    def set_provider(self, provider: str | None) -> None: ...


class MemoryKeyStore:
    def __init__(self) -> None:
        self._key: str | None = None
        self._provider: str | None = None

    def get_provider(self) -> str | None:
        return self._provider

    def set_provider(self, provider: str | None) -> None:
        self._provider = provider

    def get_key(self) -> str | None:
        return self._key

    def set_key(self, key: str | None) -> None:
        self._key = key or None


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
    llm_provider: str | None = None  # which provider the key is for, or "codex_cli" (no key)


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
    key = _keys(request).get_key()
    return {
        "keep_media_default": s.keep_media_default,
        "metrics_only": s.metrics_only,
        "llm_provider": getattr(_keys(request), "get_provider", lambda: None)(),
        "llm_providers": list(LLM_CHOICES),
        "api_key_set": bool(key),
        "api_key_masked": mask_key(key),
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
    s.metrics_only = body.metrics_only
    return record


@router.get("/settings")
def get_settings(request: Request) -> dict[str, Any]:
    return _view(request)


@router.put("/settings")
def put_settings(request: Request, body: SettingsIn) -> dict[str, Any]:
    s = _state(request)
    s.keep_media_default = body.keep_media_default
    s.metrics_only = body.metrics_only
    if body.llm_provider is not None:
        if body.llm_provider not in LLM_CHOICES:
            raise HTTPException(422, "Unknown AI provider.")
        setter = getattr(_keys(request), "set_provider", None)
        if setter is not None:
            setter(body.llm_provider)
    if body.api_key is not None:
        _keys(request).set_key(body.api_key.strip() or None)
    return _view(request)
