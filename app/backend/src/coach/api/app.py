"""FastAPI app factory. Binds to loopback only; serves the static frontend if built."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from coach.api import intake

HOST = "127.0.0.1"
PORT = 8000
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[4] / "frontend" / "out"


def default_upload_dir() -> Path:
    return Path(os.environ.get("COACH_UPLOAD_DIR") or Path(tempfile.gettempdir()) / "coach-uploads")


def create_app(
    runner: intake.PipelineRunner | None = None,
    upload_dir: Path | None = None,
    static_dir: Path | None = None,
    run_async: bool = True,
) -> FastAPI:
    app = FastAPI(title="AI Presentation Coach")
    app.state.host = HOST
    app.state.jobs = intake.JobStore(
        upload_dir or default_upload_dir(), runner or intake.default_runner, run_async
    )

    # --- router registration (integrator wires later routers here) ---
    app.include_router(intake.router, prefix="/api")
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
