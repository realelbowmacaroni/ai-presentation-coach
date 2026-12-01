"""Local BYOK key store and the Metrics-Only switch.

Optional API keys are kept per provider in the per-user app data folder (the OS
keyring is used first when the optional ``keyring`` package and a backend are
available). Keys never live in the repo, are never logged, never appear in
``repr`` or exceptions, and the UI getter only returns the last 4 characters.

Metrics-Only means zero third-party egress: ``is_metrics_only()`` is true when
the user toggled it on or no key is set.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from coach.storage.store import user_data_dir

PROVIDERS = ("openai", "gemini", "anthropic", "openrouter", "asr_api")
# Providers the user can pick for the text LLM (Slot G). Never ``asr_api``.
LLM_PROVIDERS = ("gemini", "openai", "anthropic", "openrouter")
SERVICE = "ai-presentation-coach"
MASK_PREFIX = "****"
# One lock for every read-modify-write of keys.json / settings.json in this process, shared
# by all KeyStore objects (the settings route and the pipeline each make their own), so two
# saves at the same moment cannot drop each other's change (#317).
_FILE_LOCK = threading.RLock()


class KeyStoreError(ValueError):
    """Raised for caller mistakes. Messages never contain key material."""


def mask(secret: str | None) -> str | None:
    """Last 4 characters only; short secrets are fully hidden."""
    if not secret:
        return None
    return MASK_PREFIX + secret[-4:] if len(secret) > 4 else MASK_PREFIX


def _check(provider: str) -> str:
    if provider not in PROVIDERS:
        raise KeyStoreError(f"unknown provider (expected one of {', '.join(PROVIDERS)})")
    return provider


def llm_provider_entries(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Selectable keyed providers in config order: id, label, recommended."""
    section = ((config.get("llm") or {}).get("providers")) or {}
    return [
        {
            "id": pid,
            "label": str((section[pid] or {}).get("label", pid)),
            "recommended": bool((section[pid] or {}).get("recommended", False)),
        }
        for pid in section
        if pid in LLM_PROVIDERS
    ]


def provider_label(config: dict[str, Any], provider: str | None) -> str | None:
    for entry in llm_provider_entries(config):
        if entry["id"] == provider:
            return str(entry["label"])
    return None


def default_provider(config: dict[str, Any]) -> str:
    """The config default if it is a keyed provider, else the first keyed one."""
    configured = str((config.get("llm") or {}).get("provider", ""))
    configured = {"anthropic_api": "anthropic"}.get(configured, configured)
    ids = [e["id"] for e in llm_provider_entries(config)]
    return configured if configured in ids else (ids[0] if ids else LLM_PROVIDERS[0])


def _keyring() -> Any | None:
    try:
        import keyring  # optional, not a declared dependency

        keyring.get_keyring()
        return keyring
    except Exception:  # noqa: BLE001 - no usable backend: fall back to the file
        return None


class KeyStore:
    def __init__(self, data_dir: str | Path | None = None, *, use_keyring: bool = True):
        self.dir = Path(data_dir) if data_dir is not None else user_data_dir()
        self._keyring = _keyring() if use_keyring else None

    def __repr__(self) -> str:
        return f"KeyStore(providers_set={len(self.providers_set())})"

    __str__ = __repr__

    # ------------------------------------------------------------ files

    @property
    def _keys_path(self) -> Path:
        return self.dir / "keys.json"

    @property
    def _settings_path(self) -> Path:
        return self.dir / "settings.json"

    def _read(self, path: Path) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, path: Path, data: dict[str, Any]) -> None:
        """Replace ``path`` atomically through a temporary file unique to this write."""
        self.dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.dir, prefix=f".{path.stem}-", suffix=".tmp")
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(data))
            with contextlib.suppress(OSError):
                tmp.chmod(0o600)
            os.replace(tmp, path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    def _update(self, path: Path, change: Callable[[dict[str, Any]], bool | None]) -> None:
        """Read, change and write ``path`` under the shared lock. ``change`` returning False
        means nothing changed, so nothing is written."""
        with _FILE_LOCK:
            data = self._read(path)
            if change(data) is not False:
                self._write(path, data)

    # ------------------------------------------------------------- keys

    def set_key(self, provider: str, secret: str | None) -> None:
        """Store a key; a blank or None value removes it."""
        _check(provider)
        secret = (secret or "").strip()
        if not secret:
            self.clear_key(provider)
            return
        if self._keyring is not None:
            try:
                self._keyring.set_password(SERVICE, provider, secret)
            except Exception:  # noqa: BLE001 - fall back to the local file; never log the key
                self._keyring = None
            else:
                self._drop_file_key(provider)
                return
        self._update(self._keys_path, lambda data: data.update({provider: secret}))

    def _drop_file_key(self, provider: str) -> None:
        self._update(self._keys_path, lambda data: data.pop(provider, None) is not None)

    def clear_key(self, provider: str) -> None:
        _check(provider)
        if self._keyring is not None:
            with contextlib.suppress(Exception):
                self._keyring.delete_password(SERVICE, provider)
        self._drop_file_key(provider)

    def get_secret(self, provider: str) -> str | None:
        """Full key for server-side use only (the call to the provider). Never
        pass the result to the UI, a log line or an exception."""
        _check(provider)
        if self._keyring is not None:
            try:
                value = self._keyring.get_password(SERVICE, provider)
            except Exception:  # noqa: BLE001
                value = None
            if value:
                return value
        value = self._read(self._keys_path).get(provider)
        return value if isinstance(value, str) and value.strip() else None

    def get_masked(self, provider: str) -> str | None:
        """UI-safe getter: last 4 characters only."""
        return mask(self.get_secret(provider))

    def providers_set(self) -> list[str]:
        return [p for p in PROVIDERS if self.get_secret(p)]

    def ui_status(self) -> dict[str, Any]:
        return {
            "keys": {p: self.get_masked(p) for p in PROVIDERS},
            "metrics_only": self.is_metrics_only(),
            "metrics_only_toggle": self.metrics_only_toggle(),
        }

    # ------------------------------------------------- selected provider

    def selected_provider(self) -> str | None:
        """The text-LLM provider picked in Settings, or None when never picked."""
        value = self._read(self._settings_path).get("llm_provider")
        return value if value in LLM_PROVIDERS else None

    def set_selected_provider(self, provider: str) -> None:
        if provider not in LLM_PROVIDERS:
            raise KeyStoreError(f"unknown provider (expected one of {', '.join(LLM_PROVIDERS)})")
        self._update(self._settings_path, lambda data: data.update({"llm_provider": provider}))

    # ----------------------------------------------------- metrics-only

    def metrics_only_toggle(self) -> bool:
        return bool(self._read(self._settings_path).get("metrics_only", False))

    def set_metrics_only(self, on: bool) -> None:
        self._update(self._settings_path, lambda data: data.update({"metrics_only": bool(on)}))

    # ----------------------------------------------------- keep video

    def keep_media_toggle(self) -> bool:
        """Whether uploads keep their video after measuring. Off unless the user turned it on."""
        return self._read(self._settings_path).get("keep_media_default") is True

    def set_keep_media(self, on: bool) -> None:
        self._update(self._settings_path, lambda data: data.update({"keep_media_default": bool(on)}))

    def is_metrics_only(self) -> bool:
        """True when the user toggled Metrics-Only on or no key is set."""
        return self.metrics_only_toggle() or not self.providers_set()

    # -------------------------------------------------- compute (OPT-1)

    def compute_settings(self) -> dict[str, Any] | None:
        """The saved hardware-allocation settings (raw; validated by ``coach.compute.plan``)."""
        value = self._read(self._settings_path).get("compute")
        return value if isinstance(value, dict) else None

    def set_compute_settings(self, value: dict[str, Any]) -> None:
        self._update(self._settings_path, lambda data: data.update({"compute": dict(value)}))
