"""FastAPI app factory. Binds to loopback only; serves the static frontend if built."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from coach.api import criteria, intake, report, settings
from coach.config import load_config
from coach.settings.keys import KeyStore, default_provider, is_cli_provider

HOST = "127.0.0.1"
PORT = 8000
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[4] / "frontend" / "out"

# Host names the local server answers to. A web page on another site can make the
# browser send requests here; checking Host blocks DNS rebinding and checking Origin on
# state-changing requests blocks cross-site form posts. "testserver" is the host name of
# Starlette's test client; it is a single-label name that no public DNS can return.
ALLOWED_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1", "testserver"})
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _hostname(netloc: str) -> str:
    """Host name of a ``host[:port]`` value, lower-cased, without IPv6 brackets."""
    return (urlsplit(f"//{netloc}").hostname or "").lower()


def request_allowed(method: str, host: str, origin: str | None, referer: str | None,
                    allowed: frozenset[str] = ALLOWED_HOSTNAMES) -> bool:
    """True when the request is addressed to this machine and, for writes, comes from a
    page served from this machine (any loopback port, so a split dev setup still works)."""
    if _hostname(host) not in allowed:
        return False
    if method.upper() not in _UNSAFE_METHODS:
        return True
    source = origin or referer
    if not source:
        return True  # non-browser clients (launcher probe, tests) send neither
    if source == "null":
        return False
    return (urlsplit(source).hostname or "").lower() in allowed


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
) -> FastAPI:
    app = FastAPI(title="AI Presentation Coach")
    app.state.host = HOST

    @app.middleware("http")
    async def local_only(request: Request, call_next):  # type: ignore[no-untyped-def]
        headers = request.headers
        if not request_allowed(
            request.method, headers.get("host", ""), headers.get("origin"), headers.get("referer")
        ):
            return PlainTextResponse("Forbidden", status_code=403)
        return await call_next(request)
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

    uvicorn.run(create_app(), host=HOST, port=PORT)


if __name__ == "__main__":
    main()
