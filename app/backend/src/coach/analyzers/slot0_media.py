"""Slot 0 adapter: ffmpeg demux, audio normalisation and frame extraction
(every source frame, or sampled at a fixed rate and downscaled when configured).

Satisfies ``coach.slots.Slot0Demuxer``. Audio is normalised to mono 16 kHz PCM. Frames are
written at the source frame rate into a private temp dir (pixels stay in the adapter; callers
get ``FrameRef`` values and can resolve them with ``frame_path``). Standard library only.
"""

from __future__ import annotations

import array
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Self

from coach.slots import AudioClip, DemuxResult, FrameRef

SAMPLE_RATE = 16000


class MediaError(ValueError):
    """The media file cannot be demuxed."""


class NoAudioStreamError(MediaError):
    """The file has no audio stream."""


class NoVideoStreamError(MediaError):
    """The file has no video stream."""


class FFmpegNotFoundError(MediaError):
    """ffmpeg or ffprobe could not be located."""


def _locate(name: str, configured: str | None) -> str:
    if configured:
        p = Path(configured)
        if p.is_dir():
            for cand in (p / name, p / f"{name}.exe"):
                if cand.is_file():
                    return str(cand)
        elif p.is_file():
            return str(p)
        raise FFmpegNotFoundError(f"{name} not found at the configured location")
    found = shutil.which(name)
    if not found:
        raise FFmpegNotFoundError(
            f"{name} not found on PATH; install ffmpeg or configure its location"
        )
    return found


def _parse_fps(rate: str | None) -> float:
    if not rate or rate == "0/0":
        return 0.0
    num, _, den = rate.partition("/")
    try:
        d = float(den) if den else 1.0
        return float(num) / d if d else 0.0
    except ValueError:
        return 0.0


def parse_probe(probe: dict) -> dict:
    """Reduce ffprobe JSON to the facts the adapter needs."""
    streams = probe.get("streams", [])
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    video = [
        s
        for s in streams
        if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
    ]
    try:
        duration = float(probe.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        duration = 0.0
    fps = 0.0
    if video:
        fps = _parse_fps(video[0].get("avg_frame_rate")) or _parse_fps(video[0].get("r_frame_rate"))
    return {"has_audio": bool(audio), "has_video": bool(video), "duration_s": duration, "fps": fps}


def read_wav(path: str | Path) -> AudioClip:
    """Read a 16-bit PCM mono WAV into an ``AudioClip`` of floats in [-1, 1]."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise MediaError("expected 16-bit mono WAV")
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    pcm = array.array("h")
    pcm.frombytes(raw)
    if sys.byteorder == "big":
        pcm.byteswap()
    return AudioClip(samples=tuple(s / 32768.0 for s in pcm), sample_rate=rate)


class FFmpegDemuxer:
    """Slot 0 implementation backed by the ffmpeg and ffprobe binaries."""

    def __init__(
        self,
        ffmpeg: str | None = None,
        ffprobe: str | None = None,
        require_video: bool = True,
        sample_fps: float | None = None,
        max_height: int | None = None,
    ) -> None:
        """``sample_fps``/``max_height`` (both optional) make frame extraction sample at a fixed
        rate and downscale, instead of writing every source frame at full size."""
        self._ffmpeg_cfg = ffmpeg
        self.sample_fps = sample_fps if sample_fps and sample_fps > 0 else None
        self.max_height = max_height if max_height and max_height > 0 else None
        self._ffprobe_cfg = ffprobe
        self.require_video = require_video
        self._tmp: tempfile.TemporaryDirectory | None = None
        self.wav_path: Path | None = None
        self.frames_dir: Path | None = None

    # -- lifecycle
    def close(self) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None
            self.wav_path = None
            self.frames_dir = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def frame_path(self, ref: FrameRef) -> Path:
        if self.frames_dir is None:
            raise MediaError("no frames available; call demux first")
        return self.frames_dir / f"f{ref.index:06d}.jpg"

    # -- helpers
    def _run(self, args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(args, capture_output=True, text=True, check=False)

    def _probe(self, media_path: str) -> dict:
        exe = _locate("ffprobe", self._ffprobe_cfg)
        r = self._run(
            [
                exe,
                "-v",
                "error",
                "-show_entries",
                (
                    "format=duration:stream=codec_type,avg_frame_rate,r_frame_rate:"
                    "stream_disposition=attached_pic"
                ),
                "-of",
                "json",
                media_path,
            ]
        )
        if r.returncode != 0:
            raise MediaError(f"cannot read media: {r.stderr.strip()[:200]}")
        try:
            return parse_probe(json.loads(r.stdout))
        except json.JSONDecodeError as e:
            raise MediaError("cannot parse ffprobe output") from e

    # -- Slot 0
    def demux(self, media_path: str) -> DemuxResult:
        if not Path(media_path).is_file():
            raise MediaError("media file not found")
        info = self._probe(media_path)
        if not info["has_audio"]:
            raise NoAudioStreamError("the file has no audio stream")
        if self.require_video and not info["has_video"]:
            raise NoVideoStreamError("the file has no video stream")
        ffmpeg = _locate("ffmpeg", self._ffmpeg_cfg)
        self.close()
        self._tmp = tempfile.TemporaryDirectory(prefix="coach-slot0-")
        root = Path(self._tmp.name)
        wav = root / "audio.wav"
        r = self._run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", media_path, "-vn", "-ac", "1",
             "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(wav)]
        )
        if r.returncode != 0:
            raise MediaError(f"audio extraction failed: {r.stderr.strip()[:300]}")
        self.wav_path = wav
        clip = read_wav(wav)

        frames: tuple[FrameRef, ...] = ()
        fps = info["fps"]
        if info["has_video"]:
            fdir = root / "frames"
            fdir.mkdir()
            filters: list[str] = []
            if self.sample_fps:
                filters.append(f"fps={self.sample_fps:g}")
                fps = float(self.sample_fps)
            if self.max_height:
                filters.append(f"scale=-2:'min({self.max_height},ih)'")
            vf = ["-vf", ",".join(filters)] if filters else []
            timing = [] if self.sample_fps else ["-fps_mode", "passthrough"]
            r = self._run(
                [ffmpeg, "-y", "-loglevel", "error", "-i", media_path, "-an", *vf, *timing,
                 "-q:v", "3", str(fdir / "f%06d.jpg")]
            )
            if r.returncode != 0:
                raise MediaError(f"frame extraction failed: {r.stderr.strip()[:300]}")
            self.frames_dir = fdir
            n = len(list(fdir.glob("f*.jpg")))
            frames = tuple(FrameRef(t=(i / fps if fps else 0.0), index=i + 1) for i in range(n))
        duration = info["duration_s"] or clip.duration_s
        return DemuxResult(audio=clip, frames=frames, duration_s=duration, frame_fps=fps)
