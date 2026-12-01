"""Intake route: one video plus an optional deck PDF becomes a background job.

The pipeline is reached only through an injectable ``PipelineRunner`` so the
route can be tested with fakes and the real pipeline can be wired in later.
"""

from __future__ import annotations

import json
import logging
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

from coach.config import load_config

_log = logging.getLogger(__name__)

VIDEO_EXTS = frozenset({".mp4", ".mov", ".m4v", ".webm", ".mkv"})
MAX_VIDEO_BYTES = 2 * 1024**3
MAX_PDF_BYTES = 50 * 1024**2
TALK_TYPES = ("deck", "voice_only")
SETTINGS = ("class", "pitch", "lab", "other")
DELIVERY_OVERRIDES = ("props", "demo", "mixed")
# Largest request body /api/intake accepts: both files at their limits plus room for the
# small form fields and multipart framing. Enforced before the body is read (app.py).
MAX_INTAKE_BODY_BYTES = MAX_VIDEO_BYTES + MAX_PDF_BYTES + 1024**2
_CHUNK = 1024 * 1024
_SID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


def form_flag(value: str | None) -> bool:
    """A yes/no form field. Only an explicit yes counts: "0", "false", "no" and "" are no."""
    return value is not None and value.strip().lower() in _TRUE_VALUES


def valid_session_id(sid: str) -> bool:
    """Guards the per-session folder name against path tricks."""
    return _SID_RE.fullmatch(sid) is not None


@dataclass(frozen=True)
class JobRequest:
    """Everything a pipeline run needs. Paths point into the app upload dir."""

    session_id: str
    video_path: Path
    pdf_path: Path | None
    talk_type: str
    setting: str
    keep_media: bool
    metrics_only: bool
    delivery_override: str | None = None
    goal: str | None = None
    approved_criteria: tuple[str, ...] = ()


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
    notice: str | None = None  # plain-words note for the progress page (e.g. a CPU fallback)
    result: dict[str, Any] | None = None
    request: JobRequest | None = field(default=None, repr=False)


class JobStore:
    """In-memory session registry plus the single-worker job lock."""

    def __init__(
        self,
        upload_dir: Path,
        runner: PipelineRunner,
        run_async: bool = True,
    ):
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
            state = self._sessions.get(sid)
        return state

    def kept_video(self, sid: str) -> Path | None:
        """Path of the kept video; None if not kept."""
        state = self.get(sid)
        req = state.request if state is not None else None
        if req is None:
            return None
        return req.video_path if req.keep_media and req.video_path.is_file() else None

    def finished_ids(self) -> list[str]:
        """Ids of finished jobs held in memory, newest first (insertion order, reversed)."""
        with self._lock:
            return [sid for sid, st in reversed(self._sessions.items()) if st.status == "done"]

    def discard(self, sid: str) -> None:
        """Forget a session that never started (a rejected upload) and delete its folder."""
        with self._lock:
            self._sessions.pop(sid, None)
        shutil.rmtree(self.upload_dir / sid, ignore_errors=True)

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

                # Optional side channel: a runner may call ``progress.note(text)`` (OPT-1 fallback).
                def _note(text: str) -> None:
                    cur = self.get(sid)
                    msg = str(text)
                    combined = (
                        f"{cur.notice} {msg}"
                        if cur and cur.notice and msg not in cur.notice
                        else msg
                    )
                    self._update(sid, notice=combined)

                progress.note = _note  # type: ignore[attr-defined]
                result = self.runner(request, progress)
                self._update(sid, status="done", stage="done", progress=1.0, result=result)
            except Exception as exc:  # noqa: BLE001 - surfaced to the user as a job error
                # Server log only: the exception type, never its text (it can echo transcript content).
                _log.warning("job %s failed: %s", sid[:8], type(exc).__name__)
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


def _save(upload: UploadFile, dest: Path, limit: int) -> None:
    size = 0
    with open(dest, "wb") as f:
        while chunk := upload.file.read(_CHUNK):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, "File is too large.")
            f.write(chunk)


router = APIRouter()


def _parse_criteria(raw: str | None) -> tuple[str, ...]:
    """Approved criteria arrive as a JSON list of strings, checked against config limits."""
    if raw is None or not raw.strip():
        return ()
    limits = load_config()[0]["criteria"]
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(422, "Approved criteria must be a JSON list of strings.") from None
    if not isinstance(data, list) or not all(isinstance(i, str) for i in data):
        raise HTTPException(422, "Approved criteria must be a JSON list of strings.")
    items = tuple(i.strip() for i in data)
    if any(not i for i in items):
        raise HTTPException(422, "Approved criteria cannot be empty.")
    if len(items) > int(limits["max_items"]):
        raise HTTPException(422, "Too many approved criteria.")
    if any(len(i) > int(limits["max_chars_per_item"]) for i in items):
        raise HTTPException(422, "An approved criterion is too long.")
    return items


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
    delivery_override: str | None = Form(None),
    goal: str | None = Form(None),
    approved_criteria: str | None = Form(None),
) -> dict[str, str]:
    if not form_flag(consent):
        raise HTTPException(400, "Consent of the person recorded is required.")
    has_pdf = pdf is not None and bool(pdf.filename)
    inferred = "deck" if has_pdf else "voice_only"
    talk_type = inferred if talk_type in (None, "", "auto") else talk_type
    if talk_type not in TALK_TYPES:
        raise HTTPException(422, "Invalid talk type.")
    if talk_type == "deck" and not has_pdf:
        raise HTTPException(422, "A talk with slides needs the deck as a PDF.")
    if setting not in SETTINGS:
        raise HTTPException(422, "Invalid setting.")
    delivery_override = (delivery_override or "").strip().lower() or None
    if delivery_override is not None and delivery_override not in DELIVERY_OVERRIDES:
        raise HTTPException(422, "Invalid delivery override.")
    goal = (goal or "").strip() or None
    if goal is not None and len(goal) > int(load_config()[0]["intake"]["goal_max_chars"]):
        raise HTTPException(422, "The goal or rubric is too long.")
    criteria = _parse_criteria(approved_criteria)
    ext = Path(video.filename or "").suffix.lower()
    if ext not in VIDEO_EXTS:
        raise HTTPException(415, "Unsupported video type.")
    if has_pdf and Path(pdf.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(415, "Deck must be a PDF.")

    store = _store(request)
    sid = store.create()
    d = store.upload_dir / sid
    vpath = d / f"video{ext}"
    ppath: Path | None = None
    try:
        d.mkdir(parents=True, exist_ok=True)
        _save(video, vpath, MAX_VIDEO_BYTES)
        if has_pdf and talk_type == "deck":
            ppath = d / "deck.pdf"
            _save(pdf, ppath, MAX_PDF_BYTES)  # type: ignore[arg-type]
            with open(ppath, "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise HTTPException(415, "Deck must be a PDF.")
    except HTTPException:
        store.discard(sid)  # 413, 415, failed PDF check: no stuck "queued" session, no folder
        raise
    except OSError:
        store.discard(sid)  # disk error while saving
        raise HTTPException(500, "Could not save the upload.") from None
    from coach.api.settings import settings_state

    # The Settings switches count too, as in the criteria draft route (#167, #221), including
    # a Metrics-Only saved before the app restarted (#317). Keep-media: the form's explicit
    # choice wins; without one, the saved default applies (deleting stays the default).
    saved = settings_state(request.app.state)
    keep = form_flag(keep_media) if keep_media is not None else bool(saved.keep_media_default)
    store.submit(
        JobRequest(
            session_id=sid,
            video_path=vpath,
            pdf_path=ppath,
            talk_type=talk_type,
            setting=setting,
            keep_media=keep,
            metrics_only=form_flag(metrics_only) or saved.metrics_only,
            delivery_override=delivery_override,
            goal=goal,
            approved_criteria=criteria,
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
        "notice": state.notice,
    }


@router.api_route("/session/{session_id}/media", methods=["GET", "HEAD"])
def media(request: Request, session_id: str) -> FileResponse:
    """Stream the kept video for report playback. 404 when it was not kept
    (the default) or has already been deleted. HEAD answers with the same
    status and headers as GET and no body."""
    path = _store(request).kept_video(session_id)
    if path is None:
        raise HTTPException(404, "The video for this session was not kept.")
    return FileResponse(path)


@router.get("/sessions")
def list_sessions(request: Request) -> dict[str, list[str]]:
    """Ids of reports finished in this app run, newest first. They last until the app closes."""
    return {"sessions": _store(request).finished_ids()}
