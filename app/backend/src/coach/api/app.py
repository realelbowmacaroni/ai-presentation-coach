"""FastAPI app factory. Binds to loopback only; serves the static frontend if built."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from coach.api import intake, report, settings
from coach.config import load_config
from coach.settings.keys import PROVIDERS, KeyStore
from coach.storage.results import ResultStore

HOST = "127.0.0.1"
PORT = 8000
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[4] / "frontend" / "out"


class ProviderKeyStore:
    """Adapts the per-provider BYOK store (settings/keys.py) to the single-key
    settings router: the key belongs to the configured API provider."""

    def __init__(self, store: KeyStore | None = None, provider: str | None = None) -> None:
        self._store = store
        self._provider = provider

    def _backend(self) -> tuple[KeyStore, str]:
        store = self._store or KeyStore()
        provider = self._provider
        if provider is None:
            configured = str((load_config()[0].get("llm") or {}).get("provider", ""))
            configured = {"anthropic_api": "anthropic"}.get(configured, configured)
            provider = configured if configured in PROVIDERS else "anthropic"
        return store, provider

    def get_key(self) -> str | None:
        store, provider = self._backend()
        return store.get_secret(provider)

    def set_key(self, key: str | None) -> None:
        store, provider = self._backend()
        store.set_key(provider, key)


def default_upload_dir() -> Path:
    return Path(os.environ.get("COACH_UPLOAD_DIR") or Path(tempfile.gettempdir()) / "coach-uploads")


def create_app(
    runner: intake.PipelineRunner | None = None,
    upload_dir: Path | None = None,
    static_dir: Path | None = None,
    run_async: bool = True,
    key_store: settings.KeyStore | None = None,
    db_path: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="AI Presentation Coach")
    app.state.host = HOST
    app.state.jobs = intake.JobStore(
        upload_dir or default_upload_dir(),
        runner or intake.default_runner,
        run_async,
        # Per-user data folder by default; beside the uploads when a caller passes its own.
        ResultStore(db_path or (upload_dir / "coach.db" if upload_dir else None)),
    )

    # --- router registration (integrator wires later routers here) ---
    app.include_router(intake.router, prefix="/api")
    app.include_router(report.router, prefix="/api")
    app.include_router(settings.router, prefix="/api")
    app.state.key_store = key_store or ProviderKeyStore()
    # --- end router registration ---

    static = static_dir if static_dir is not None else DEFAULT_STATIC_DIR
    if static.is_dir():  # mounted last so API routes win
        app.mount("/", StaticFiles(directory=static, html=True), name="frontend")
    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
