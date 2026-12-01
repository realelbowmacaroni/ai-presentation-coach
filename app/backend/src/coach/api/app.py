"""FastAPI app factory. Binds to loopback only; serves the static frontend if built."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Collection
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from coach.api import criteria, intake, report, settings
from coach.config import load_config
from coach.settings.keys import KeyStore, default_provider, is_cli_provider

HOST = "127.0.0.1"
PORT = 8000
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# The FastAPI TestClient default Host. Accepted by the factory default only so the many
# route tests that use ``TestClient(create_app(...))`` keep working; ``main()`` serves
# with LOOPBACK_HOSTS alone. A browser cannot be made to send this Host to the app.
TEST_CLIENT_HOST = "testserver"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[4] / "frontend" / "out"

def _host_name(netloc: str) -> str:
    """Host part of a ``Host`` header or URL authority: lowercase, no port, no brackets."""
    netloc = netloc.strip().lower()
    if netloc.startswith("["):
        return netloc[1:].partition("]")[0]
    if netloc.count(":") == 1:
        return netloc.partition(":")[0]
    return netloc


def _origin_host(origin: str) -> str | None:
    """Host of an ``Origin`` header, or None when it is not an http(s) origin (e.g. ``null``)."""
    try:
        parts = urlsplit(origin.strip())
        if parts.scheme not in ("http", "https") or not parts.netloc:
            return None
        return (parts.hostname or "").lower() or None
    except ValueError:
        return None


def _reject(detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=403)


def _install_local_only_guard(app: FastAPI, allowed_hosts: Collection[str]) -> None:
    """Refuse requests that did not come from this machine's own pages (#274).

    Host must be a loopback name (any port), which blocks DNS rebinding. A state-changing
    request that carries an Origin must name a loopback origin (any port, so the Next.js
    dev server on another loopback port still works), which blocks cross-site form posts.
    Requests without an Origin (curl, the desktop launcher) are not browser cross-site ones.
    """
    allowed = frozenset(h.lower() for h in allowed_hosts)

    @app.middleware("http")
    async def local_only(request: Request, call_next):  # type: ignore[no-untyped-def]
        if _host_name(request.headers.get("host", "")) not in allowed:
            return _reject("This app only answers requests from this computer.")
        if request.method not in _SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and _origin_host(origin) not in allowed:
                return _reject("Requests from other sites are not allowed.")
        return await call_next(request)


class ExportedSite(StaticFiles):
    """Static files for a Next.js export. The browser asks for a page's RSC prefetch as
    ``/settings/__next.settings.__PAGE__.txt`` but the export writes it as
    ``/settings/__next.settings/__PAGE__.txt``; map one to the other instead of 404ing."""

    async def get_response(self, path, scope):  # type: ignore[no-untyped-def]
        # ``path`` is relative and uses the OS separator.
        rel = Path(path)
        name = rel.name
        if name.startswith("__next.") and name.endswith(".txt") and not (Path(self.directory) / rel).is_file():
            head, _, last = name[:-4].rpartition(".")
            alt = rel.parent / head / f"{last}.txt"
            if head.startswith("__next.") and last and (Path(self.directory) / alt).is_file():
                path = str(alt)
        return await super().get_response(path, scope)


class ProviderKeyStore:
    """Adapts the per-provider BYOK store (settings/keys.py) to the settings router.

    The key belongs to the selected provider: the Settings choice if there is one, else
    ``provider`` (when given), else the config default."""

    def __init__(self, store: KeyStore | None = None, provider: str | None = None) -> None:
        self._store = store
        self._provider = provider

    @property
    def backend(self) -> KeyStore:
        if self._store is None:
            self._store = KeyStore()
        return self._store

    def selected_provider(self) -> str:
        return (
            self.backend.selected_provider()
            or self._provider
            or default_provider(load_config()[0])
        )

    def set_selected_provider(self, provider: str) -> None:
        self.backend.set_selected_provider(provider)

    def key_set(self, provider: str) -> bool:
        if is_cli_provider(provider):
            return False  # the local command needs no key
        return bool(self.backend.get_secret(provider))

    def get_key(self) -> str | None:
        provider = self.selected_provider()
        return None if is_cli_provider(provider) else self.backend.get_secret(provider)

    def set_key(self, key: str | None) -> None:
        provider = self.selected_provider()
        if not is_cli_provider(provider):
            self.backend.set_key(provider, key)


def default_upload_dir() -> Path:
    return Path(os.environ.get("COACH_UPLOAD_DIR") or Path(tempfile.gettempdir()) / "coach-uploads")


def create_app(
    runner: intake.PipelineRunner | None = None,
    upload_dir: Path | None = None,
    static_dir: Path | None = None,
    run_async: bool = True,
    key_store: settings.KeyStore | None = None,
    allowed_hosts: Collection[str] = LOOPBACK_HOSTS | {TEST_CLIENT_HOST},
) -> FastAPI:
    app = FastAPI(title="AI Presentation Coach")
    _install_local_only_guard(app, allowed_hosts)
    app.state.host = HOST

    app.state.jobs = intake.JobStore(
        upload_dir or default_upload_dir(),
        runner or intake.default_runner,
        run_async,
    )

    # --- router registration (integrator wires later routers here) ---
    app.include_router(intake.router, prefix="/api")
    app.include_router(report.router, prefix="/api")
    app.include_router(settings.router, prefix="/api")
    app.include_router(criteria.router, prefix="/api")
    app.state.key_store = key_store or ProviderKeyStore()
    # --- end router registration ---

    static = static_dir if static_dir is not None else DEFAULT_STATIC_DIR
    if static.is_dir():  # mounted last so API routes win
        app.mount("/", ExportedSite(directory=static, html=True), name="frontend")
    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(allowed_hosts=LOOPBACK_HOSTS), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
