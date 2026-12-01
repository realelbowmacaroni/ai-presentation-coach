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
        self._metrics_only = False
        self._keep_media = False
        self._compute: dict[str, Any] | None = None

    def saved_keep_media(self) -> bool:
        return self._keep_media

    def save_keep_media(self, on: bool) -> None:
        self._keep_media = bool(on)

    def saved_compute(self) -> dict[str, Any] | None:
        return self._compute

    def save_compute(self, value: dict[str, Any]) -> None:
        self._compute = dict(value)

    def saved_metrics_only(self) -> bool:
        return self._metrics_only

    def save_metrics_only(self, on: bool) -> None:
        self._metrics_only = bool(on)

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


def settings_state(app_state: Any) -> SettingsState:
    """The app's settings, created on first use.

    Metrics-Only is seeded from the key store's saved value, so a switch the user turned on
    stays on after the app restarts (#317). Every route that honours Metrics-Only reads it
    through here, not through ``app.state`` directly, so the saved value is never skipped.
    """
    if not hasattr(app_state, "settings_state"):
        state = SettingsState()
        store = getattr(app_state, "key_store", None)
        saved = getattr(store, "saved_metrics_only", None)
        if callable(saved):
            try:
                state.metrics_only = bool(saved())
            except Exception:  # noqa: BLE001 - unreadable store: start with the switch on, not off
                state.metrics_only = True
        state.keep_media_default = _saved_keep_media(store)
        app_state.settings_state = state
    return app_state.settings_state


def _saved_keep_media(store: Any) -> bool:
    """The saved "keep the video" default (#326). Off when nothing is saved or it can't be read."""
    for target in (store, getattr(store, "backend", None)):
        for name in ("saved_keep_media", "keep_media_toggle"):
            read = getattr(target, name, None)
            if callable(read):
                try:
                    return bool(read())
                except Exception:  # noqa: BLE001 - unreadable store: keep the privacy default (off)
                    return False
    return False


def _save_keep_media(request: Request, on: bool) -> None:
    """Change the keep-video default in memory and in the key store, so it survives a restart."""
    _state(request).keep_media_default = on
    store = _keys(request)
    for target in (store, getattr(store, "backend", None)):
        for name in ("save_keep_media", "set_keep_media"):
            save = getattr(target, name, None)
            if callable(save):
                save(on)
                return


def _set_metrics_only(request: Request, on: bool) -> None:
    """Change Metrics-Only in memory and in the key store, so it survives a restart."""
    _state(request).metrics_only = on
    save = getattr(_keys(request), "save_metrics_only", None)
    if callable(save):
        save(on)


def _state(request: Request) -> SettingsState:
    return settings_state(request.app.state)


def _keys(request: Request) -> KeyStore:
    st = request.app.state
    if not hasattr(st, "key_store"):
        st.key_store = MemoryKeyStore()
    return st.key_store


def mask_key(key: str | None) -> str | None:
    if not key:
        return None
    return "..." + key[-4:] if len(key) > 8 else "..."


def _test_key_copy(config: dict[str, Any]) -> dict[str, Any]:
    """Copy for the Settings "Test key" button, from ``settings.test_key`` in thresholds.yaml."""
    cfg = (config.get("settings") or {}).get("test_key") or {}
    return {
        "button": cfg.get("button", ""),
        "button_busy": cfg.get("button_busy", ""),
        "failed_to_run": cfg.get("failed_to_run", ""),
        "unsaved_provider": cfg.get("unsaved_provider", ""),
        "reasons": dict(cfg.get("copy") or {}),
    }


def _keep_media_copy(config: dict[str, Any]) -> dict[str, str]:
    """Copy for the Settings "Keep the video" checkbox, from ``settings.keep_media``."""
    cfg = (config.get("settings") or {}).get("keep_media") or {}
    return {"label": cfg.get("label", ""), "detail": cfg.get("detail", "")}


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
        "test_key_copy": _test_key_copy(load_config()[0]),
        "keep_media_copy": _keep_media_copy(load_config()[0]),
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
    if body.metrics_only and not s.metrics_only:
        _set_metrics_only(request, True)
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
    if body.keep_media_default != s.keep_media_default:
        _save_keep_media(request, body.keep_media_default)
    if body.metrics_only != s.metrics_only:
        _set_metrics_only(request, body.metrics_only)
    if body.llm_provider is not None:
        keys.set_selected_provider(body.llm_provider)
    if body.api_key is not None:
        keys.set_key(body.api_key.strip() or None)
    return _view(request)


@router.post("/settings/test-key")
def post_test_key(request: Request) -> dict[str, Any]:
    """One minimal request with the saved key of the selected provider (no retry).

    Returns only ``ok`` and a ``reason`` (``ok``, ``metrics_only``, ``no_key``, ``busy``,
    ``no_credit``, ``bad_key`` or ``provider_error``); the words for each reason are served
    from ``settings.test_key`` in thresholds.yaml. Metrics-Only refuses before any adapter is
    built. Nothing from the user's recordings is sent, and the key is never returned or logged.
    """
    from coach.analyzers import llm_byok as byok

    def result(reason: str) -> dict[str, Any]:
        return {"ok": reason == "ok", "reason": reason}

    config = load_config()[0]
    section = config.get("llm") or {}
    cfg = (config.get("settings") or {}).get("test_key") or {}
    if _state(request).metrics_only:
        return result("metrics_only")
    keys = _keys(request)
    provider = keys.selected_provider()
    key = keys.get_key()
    if not key or provider not in {e["id"] for e in llm_provider_entries(config)}:
        return result("no_key")
    entry = (section.get("providers") or {}).get(provider) or {}
    try:
        byok.ByokLLM(
            provider,
            str(entry.get("model") or section.get("model") or ""),
            key,
            params={
                "timeout_s": cfg.get("timeout_s", 30),
                "max_tokens": cfg.get("max_tokens", 16),
                "temperature": section.get("temperature", 0),
            },
            retry={"attempts": 1},
            transport=getattr(request.app.state, "llm_transport", None),
        ).test_call(str(cfg.get("prompt", "")))
    except Exception as exc:  # noqa: BLE001  never echo provider details or the key
        reason = byok.classify_error(exc)
        return result(reason if reason in (cfg.get("copy") or {}) else "provider_error")
    return result("ok")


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
