"""Intake route: one video plus an optional deck PDF becomes a background job.

The pipeline is reached only through an injectable ``PipelineRunner`` so the
route can be tested with fakes and the real pipeline can be wired in later.
"""

from __future__ import annotations

import logging
import math
import re
import shutil
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

_log = logging.getLogger(__name__)

VIDEO_EXTS = frozenset({".mp4", ".mov", ".m4v", ".webm", ".mkv"})
MAX_VIDEO_BYTES = 2 * 1024**3
MAX_PDF_BYTES = 50 * 1024**2
TALK_TYPES = ("deck", "voice_only")
SETTINGS = ("class", "pitch", "lab", "other")
DELIVERY_OVERRIDES = ("Props", "Demo", "Mixed")
_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class JobRequest:
    """Everything a pipeline run needs. Paths point into the app upload dir."""

    session_id: str
    video_path: Path
    pdf_path: Path | None
    talk_type: str
    setting: str
    slide_times: list[float] | None
    keep_media: bool
    metrics_only: bool
    t_start_offset_s: float = 0.0
    delivery_override: str | None = None


ProgressFn = Callable[[str, float], None]
PipelineRunner = Callable[[JobRequest, ProgressFn], dict[str, Any]]


def default_runner(request: JobRequest, progress: ProgressFn) -> dict[str, Any]:
    """Call the real pipeline entry point, imported late so tests need no models."""
    from coach import pipeline  # type: ignore[attr-defined]

    return pipeline.run(request, progress)


@dataclass
class SessionState:
    status: str = "queued"
    progress: float = 0.0
    stage: str | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    request: JobRequest | None = field(default=None, repr=False)


class JobStore:
    """In-memory session registry plus the single-worker job lock."""

    def __init__(self, upload_dir: Path, runner: PipelineRunner, run_async: bool = True):
        self.upload_dir = Path(upload_dir)
        self.runner = runner
        self.run_async = run_async
        self._sessions: dict[str, SessionState] = {}
        self._lock = threading.Lock()
        self._job_lock = threading.Lock()  # one talk processed at a time

    def create(self) -> str:
        sid = uuid.uuid4().hex
        with self._lock:
            self._sessions[sid] = SessionState()
        return sid

    def get(self, sid: str) -> SessionState | None:
        with self._lock:
            return self._sessions.get(sid)

    def _update(self, sid: str, **kw: Any) -> None:
        with self._lock:
            state = self._sessions[sid]
            for k, v in kw.items():
                setattr(state, k, v)

    def submit(self, request: JobRequest) -> None:
        self._update(request.session_id, request=request)
        if self.run_async:
            threading.Thread(
                target=self._run, args=(request,), daemon=True, name=f"job-{request.session_id[:8]}"
            ).start()
        else:
            self._run(request)

    def _run(self, request: JobRequest) -> None:
        sid = request.session_id
        with self._job_lock:
            try:
                self._update(sid, status="running", stage="starting", progress=0.0)

                def progress(stage: str, frac: float) -> None:
                    cur = self.get(sid)
                    p = max(cur.progress if cur else 0.0, min(0.99, float(frac)))
                    self._update(sid, stage=str(stage), progress=p)

                result = self.runner(request, progress)
                self._update(sid, status="done", stage="done", progress=1.0, result=result)
            except Exception as exc:  # noqa: BLE001 - surfaced to the user as a job error
                # Server log only (never shown to the user); messages carry no local paths.
                _log.warning("job %s failed: %s: %s", sid[:8], type(exc).__name__, str(exc)[:300])
                self._update(sid, status="error", stage="failed", error=type(exc).__name__)
            finally:
                self._cleanup(request)

    def _cleanup(self, request: JobRequest) -> None:
        d = self.upload_dir / request.session_id
        if request.keep_media:
            if request.pdf_path:
                request.pdf_path.unlink(missing_ok=True)  # only the video is kept
        else:
            shutil.rmtree(d, ignore_errors=True)


def parse_slide_times(text: str | None) -> list[float] | None:
    """'0, 0:40, 1:35' or '0, 40, 95' -> sorted seconds; ValueError on junk."""
    if not text or not text.strip():
        return None
    out: list[float] = []
    for tok in re.split(r"[,\s;]+", text.strip()):
        if not tok:
            continue
        parts = tok.split(":")
        if len(parts) > 3:
            raise ValueError(tok)
        v = 0.0
        for p in parts:
            v = v * 60 + float(p)
        if v < 0 or not math.isfinite(v):
            raise ValueError(tok)
        out.append(v)
    return sorted(out)


def _save(upload: UploadFile, dest: Path, limit: int) -> None:
    size = 0
    with open(dest, "wb") as f:
        while chunk := upload.file.read(_CHUNK):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, "File is too large.")
            f.write(chunk)


router = APIRouter()


def _store(request: Request) -> JobStore:
    return request.app.state.jobs


@router.post("/intake")
def intake(
    request: Request,
    video: Annotated[UploadFile, File()],
    pdf: Annotated[UploadFile | None, File()] = None,
    consent: str | None = Form(None),
    keep_media: str | None = Form(None),
    metrics_only: str | None = Form(None),
    talk_type: str | None = Form(None),
    setting: str = Form("class"),
    slide_times: str = Form(""),
    t_start_offset_s: float = Form(0.0),
    delivery_override: str | None = Form(None),
) -> dict[str, str]:
    if not consent:
        raise HTTPException(400, "Consent of the person recorded is required.")
    has_pdf = pdf is not None and bool(pdf.filename)
    inferred = "deck" if has_pdf else "voice_only"
    talk_type = inferred if talk_type in (None, "", "auto") else talk_type
    if talk_type not in TALK_TYPES:
        raise HTTPException(422, "Invalid talk type.")
    if setting not in SETTINGS:
        raise HTTPException(422, "Invalid setting.")
    if delivery_override in ("", None):
        delivery_override = None
    elif delivery_override not in DELIVERY_OVERRIDES:
        raise HTTPException(422, "Invalid delivery override.")
    if not (0 <= t_start_offset_s < 86400):
        raise HTTPException(422, "Invalid start offset.")
    ext = Path(video.filename or "").suffix.lower()
    if ext not in VIDEO_EXTS:
        raise HTTPException(415, "Unsupported video type.")
    if has_pdf and Path(pdf.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(415, "Deck must be a PDF.")
    try:
        times = parse_slide_times(slide_times) if talk_type == "deck" else None
    except ValueError:
        raise HTTPException(422, "Could not read the slide-change times.") from None

    store = _store(request)
    sid = store.create()
    d = store.upload_dir / sid
    d.mkdir(parents=True, exist_ok=True)
    vpath = d / f"video{ext}"
    ppath: Path | None = None
    try:
        _save(video, vpath, MAX_VIDEO_BYTES)
        if has_pdf and talk_type == "deck":
            ppath = d / "deck.pdf"
            _save(pdf, ppath, MAX_PDF_BYTES)  # type: ignore[arg-type]
            with open(ppath, "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise HTTPException(415, "Deck must be a PDF.")
    except HTTPException:
        shutil.rmtree(d, ignore_errors=True)
        raise
    store.submit(
        JobRequest(
            session_id=sid,
            video_path=vpath,
            pdf_path=ppath,
            talk_type=talk_type,
            setting=setting,
            slide_times=times,
            keep_media=bool(keep_media),
            metrics_only=bool(metrics_only),
            t_start_offset_s=float(t_start_offset_s),
            delivery_override=delivery_override,
        )
    )
    return {"session_id": sid}


@router.get("/session/{session_id}/status")
def status(request: Request, session_id: str) -> dict[str, Any]:
    state = _store(request).get(session_id)
    if state is None:
        raise HTTPException(404, "No such session.")
    return {
        "status": state.status,
        "progress": state.progress,
        "stage": state.stage,
        "error": state.error,
    }


@router.api_route("/session/{session_id}/media", methods=["GET", "HEAD"])
def media(request: Request, session_id: str) -> FileResponse:
    """Stream the kept video for report playback. 404 when it was not kept
    (the default) or has already been deleted."""
    state = _store(request).get(session_id)
    req = getattr(state, "request", None) if state is not None else None
    if req is None or not req.keep_media or not req.video_path.is_file():
        raise HTTPException(404, "The video for this session was not kept.")
    return FileResponse(req.video_path)
