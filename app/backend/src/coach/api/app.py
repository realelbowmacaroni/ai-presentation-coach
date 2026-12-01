"""FastAPI app factory. Binds to loopback only; serves the static frontend if built."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Collection
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from coach.api import compute, criteria, intake, report, settings
from coach.config import load_config
from coach.settings.keys import KeyStore, default_provider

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
    """Host part of a ``Host`` header: lowercase, no port, no brackets.

    Anything that is not a plain ``host``, ``host:port`` or ``[ipv6]:port`` returns ``""``
    (never an allowed host), so forms like ``localhost:8000@evil.example`` are refused (#317).
    """
    netloc = netloc.strip().lower()
    if not netloc or any(c in netloc for c in "@/\\?# \t"):
        return ""
    if netloc.startswith("["):
        host, closed, rest = netloc[1:].partition("]")
        if not closed or (rest and not (rest[:1] == ":" and rest[1:].isdigit())):
            return ""
        return host
    host, sep, port = netloc.partition(":")
    if sep and not port.isdigit():
        return ""
    return host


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


class _BodyTooLarge(Exception):
    pass


class BodyLimit:
    """Refuse an upload that is over its route's size limit before it is written to disk (#317).

    The framework spools a multipart body to a temporary file before the route runs, so a
    check inside the route comes too late: a huge upload could fill the disk first. This
    answers 413 from ``Content-Length`` when it is too big, and otherwise counts the bytes as
    they arrive and stops reading once the limit is passed.
    """

    def __init__(self, app: ASGIApp, limits: dict[str, int]) -> None:
        self.app = app
        self.limits = dict(limits)

    @staticmethod
    async def _too_large(send: Send) -> None:
        response = JSONResponse({"detail": "File is too large."}, status_code=413)
        await send({"type": "http.response.start", "status": 413, "headers": response.raw_headers})
        await send({"type": "http.response.body", "body": response.body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = self.limits.get(scope.get("path", "")) if scope["type"] == "http" else None
        if limit is None or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers") or []).get(b"content-length")
        if length is not None:
            try:
                too_big = int(length) > limit
            except ValueError:
                too_big = True  # a malformed length is not trusted
            if too_big:
                await self._too_large(send)
                return

        seen = 0
        exceeded = False
        started = False

        async def counted_receive() -> Message:
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    raise _BodyTooLarge
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if exceeded:
                return  # the 413 below replaces whatever the route tried to answer
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted_receive, guarded_send)
        except _BodyTooLarge:
            pass
        if exceeded and not started:
            await self._too_large(send)


class ExportedSite(StaticFiles):
    """Static files for a Next.js export. The browser asks for a page's RSC prefetch as
    ``/settings/__next.settings.__PAGE__.txt`` but the export writes it as
    ``/settings/__next.settings/__PAGE__.txt``; map one to the other instead of 404ing."""

    async def get_response(self, path, scope):  # type: ignore[no-untyped-def]
        # No exported file has a colon in its path. Refusing it stops Windows alternate
        # forms such as ``index.html::$DATA`` from naming a file (#317).
        if ":" in path:
            return PlainTextResponse("Not Found", status_code=404)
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
        return bool(self.backend.get_secret(provider))

    def get_key(self) -> str | None:
        return self.backend.get_secret(self.selected_provider())

    def set_key(self, key: str | None) -> None:
        self.backend.set_key(self.selected_provider(), key)

    def saved_metrics_only(self) -> bool:
        """The Metrics-Only switch saved in the per-user settings file (#317)."""
        return self.backend.metrics_only_toggle()

    def save_metrics_only(self, on: bool) -> None:
        self.backend.set_metrics_only(on)

    def saved_compute(self) -> dict | None:
        return self.backend.compute_settings()

    def save_compute(self, value: dict) -> None:
        self.backend.set_compute_settings(value)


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
    rubric_limit = int((load_config()[0].get("intake") or {}).get("rubric_max_bytes", 1_000_000))
    app.add_middleware(
        BodyLimit,
        limits={
            "/api/intake": intake.MAX_INTAKE_BODY_BYTES,
            "/api/criteria/extract": rubric_limit + 64 * 1024,  # file plus multipart framing
        },
    )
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
    app.include_router(compute.router, prefix="/api")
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
