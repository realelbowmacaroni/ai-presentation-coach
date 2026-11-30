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
from coach.settings.keys import (
    cli_providers_enabled,
    default_provider,
    is_cli_provider,
    llm_provider_entries,
    provider_label,
)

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


def _cli_note(entries: list[dict[str, Any]], provider: str) -> str | None:
    """One line shown instead of the key field when a local-command provider is chosen."""
    if not any(e["id"] == provider and not e.get("needs_key", True) for e in entries):
        return None
    cfg = (load_config()[0].get("llm") or {}).get("cli_providers") or {}
    return str((cfg.get(provider) or {}).get("note") or "") or None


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
        "cli_note": _cli_note(entries, keys.selected_provider()),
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


def _test_result(cfg: dict[str, Any], reason: str, label: str) -> dict[str, Any]:
    return {
        "ok": reason == "ok",
        "reason": reason,
        "message": str(cfg["copy"][reason]).format(provider=label),
    }


@router.post("/settings/test-key")
def post_test_key(request: Request) -> dict[str, Any]:
    """Make one tiny request with the saved key of the selected provider.

    Nothing from the user's recordings is sent, Metrics-Only blocks the call before any
    adapter is built, and neither the key nor the provider's answer is returned or logged.
    """
    from coach.analyzers import llm_byok as byok

    config = load_config()[0]
    section = config.get("llm") or {}
    cfg = section["test_key"]
    keys = _keys(request)
    provider = keys.selected_provider()
    label = provider_label(config, provider) or ""
    if _state(request).metrics_only:
        return _test_result(cfg, "metrics_only", label)
    cli = is_cli_provider(provider)
    key = None if cli else keys.get_key()
    if (not cli and not key) or provider not in {e["id"] for e in llm_provider_entries(config)}:
        return _test_result(cfg, "no_key", label)
    entry = (section.get("providers") or {}).get(provider) or (
        section.get("cli_providers") or {}
    ).get(provider) or {}
    try:
        llm = byok.ByokLLM(
            provider,
            str(entry.get("model") or section.get("model") or ""),
            key,
            cli_runner=getattr(request.app.state, "cli_runner", None) if cli else None,
            params={
                "timeout_s": cfg["cli_timeout_s"] if cli else cfg["timeout_s"],
                "max_tokens": cfg["max_tokens"],
                "temperature": section.get("temperature", 0),
            },
            retry={"attempts": 1},
            transport=getattr(request.app.state, "llm_transport", None),
        )
        llm._complete(str(cfg["prompt"]))
    except byok.LLMOutputError:
        pass  # the provider answered, so the key was accepted
    except Exception as exc:  # noqa: BLE001  never echo provider details or the key
        reason = byok.classify_error(exc)
        return _test_result(cfg, reason if reason in cfg["copy"] else "provider_error", label)
    return _test_result(cfg, "ok", label)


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
    config = load_config()[0]
    consent = dict((config.get("copy") or {}).get("consent") or {})
    if cli_providers_enabled(config) and consent.get("egress_cli"):
        consent["egress"] = consent["egress_cli"]
    return {camel: consent[snake] for snake, camel in _CONSENT_FIELDS.items() if snake in consent}


def _ai_copy(ai: dict[str, Any], cli: bool) -> dict[str, Any]:
    """Wording for the selected provider: the local-command variant when one is chosen."""
    lines = ai.get("lines_cli") if cli and ai.get("lines_cli") else ai.get("lines")
    line = ai.get("provider_line_cli") if cli and ai.get("provider_line_cli") else ai.get("provider_line")
    return {"lines": list(lines or []), "provider_line": str(line or "")}


@router.get("/ai")
def get_ai(request: Request) -> dict[str, Any]:
    """What the AI does: all wording from ``copy.ai``, with the chosen provider label."""
    config = load_config()[0]
    ai = (config.get("copy") or {}).get("ai") or {}
    keys = _keys(request)
    provider = keys.selected_provider()
    label = provider_label(config, provider) or str(ai.get("provider_fallback", ""))
    copy = _ai_copy(ai, is_cli_provider(provider))
    return {
        "title": ai.get("title", ""),
        "lines": copy["lines"],
        "provider": provider,
        "provider_label": label,
        "provider_line": copy["provider_line"].format(provider=label),
        "key_set": keys.key_set(provider),
    }
