"""Slot interfaces (Decision D6).

One runtime-checkable Protocol per model slot from the Slot Contract Table in
docs/architecture/system-flow.md, with plain-dataclass inputs and outputs. This
module imports only the standard library: no ML or vendor packages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

# ---------------------------------------------------------------- data types


@dataclass(frozen=True)
class AudioClip:
    """Mono audio, normalised by Slot 0."""

    samples: tuple[float, ...]
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return len(self.samples) / self.sample_rate if self.sample_rate else 0.0


@dataclass(frozen=True)
class FrameRef:
    """One extracted video frame, identified by time (pixels stay in the adapter)."""

    t: float
    index: int


@dataclass(frozen=True)
class DemuxResult:
    audio: AudioClip
    frames: tuple[FrameRef, ...]
    duration_s: float
    frame_fps: float


@dataclass(frozen=True)
class Word:
    text: str
    t0: float
    t1: float


@dataclass(frozen=True)
class Transcript:
    """Verbatim, word-timestamped transcript (Slot A+B)."""

    engine: str
    verbatim: bool
    words: tuple[Word, ...]
    filler_words: tuple[Word, ...] = ()

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass(frozen=True)
class PitchTrack:
    """Speaker-normalised pitch in semitones relative to the speaker median (Slot C)."""

    times: tuple[float, ...]
    semitones: tuple[float, ...]
    clipping_ratio: float = 0.0


@dataclass(frozen=True)
class PoseSample:
    t: float
    person_detected: bool
    left_wrist: tuple[float, float] | None = None
    right_wrist: tuple[float, float] | None = None
    shoulder_width: float | None = None


@dataclass(frozen=True)
class LandmarkTrack:
    """Upper-body landmark track and the framing-gate outcome (Slot D)."""

    samples: tuple[PoseSample, ...]
    framing_ok: bool
    skip_reason: str | None = None


@dataclass(frozen=True)
class SlideMetric:
    index: int
    text: str
    word_count: int


@dataclass(frozen=True)
class SlideDeck:
    """Static PDF slide metrics (Slot E1)."""

    slides: tuple[SlideMetric, ...]


@dataclass(frozen=True)
class SlideSpan:
    index: int
    t_start: float
    t_end: float
    reading_overlap: float | None = None


@dataclass(frozen=True)
class SlideSync:
    """Audio-to-slide alignment and spoken-overlap per slide (Slot E2)."""

    spans: tuple[SlideSpan, ...]


@dataclass(frozen=True)
class ClipRef:
    t_start: float
    t_end: float


@dataclass(frozen=True)
class ClipLabel:
    t_start: float
    t_end: float
    label: str
    confidence: float = 0.0


@dataclass(frozen=True)
class LLMRequest:
    """Slot G input: transcript, gated metrics and approved criteria only."""

    transcript: str
    metrics: dict
    criteria: tuple[str, ...] = ()
    slide_timeline: tuple[SlideSpan, ...] = ()
    duration_s: float = 0.0


@dataclass(frozen=True)
class LLMResult:
    """Slot G output: raw section 4.5 payload plus the pinned run parameters."""

    payload: dict
    model: str
    prompt_version: str
    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CriteriaDraftRequest:
    """Input for drafting yes/no criteria from the user's goal or rubric text."""

    goal: str
    max_items: int
    max_chars_per_item: int


@dataclass(frozen=True)
class CriteriaDraft:
    """Drafted criteria for the user to edit and approve, plus the pinned run parameters."""

    criteria: tuple[str, ...]
    model: str
    prompt_version: str
    params: dict = field(default_factory=dict)


# ---------------------------------------------------------------- protocols


@runtime_checkable
class Slot0Demuxer(Protocol):
    """Slot 0: demux, normalise audio, extract high-FPS frames."""

    def demux(self, media_path: str) -> DemuxResult: ...


@runtime_checkable
class SlotABTranscriber(Protocol):
    """Slot A+B: verbatim timestamped ASR feeding S1, S2 and S3."""

    def transcribe(self, audio: AudioClip) -> Transcript: ...


@runtime_checkable
class SlotCProsody(Protocol):
    """Slot C: acoustic and prosody DSP (S4)."""

    def analyze(self, audio: AudioClip) -> PitchTrack: ...


@runtime_checkable
class SlotDPose(Protocol):
    """Slot D: framing gate plus pose and hands motion (B1)."""

    def track(self, frames: tuple[FrameRef, ...]) -> LandmarkTrack: ...


@runtime_checkable
class SlotE1Slides(Protocol):
    """Slot E1: static PDF slide metrics (Track A)."""

    def analyze(self, pdf_path: str) -> SlideDeck: ...


@runtime_checkable
class SlotE2Sync(Protocol):
    """Slot E2: audio-to-PDF sync and reading overlap (Track B)."""

    def sync(self, deck: SlideDeck, transcript: Transcript) -> SlideSync: ...


@runtime_checkable
class SlotFClassifier(Protocol):
    """Slot F: deferred movement-clip classifier (B2)."""

    def classify(self, clips: tuple[ClipRef, ...]) -> tuple[ClipLabel, ...]: ...


@runtime_checkable
class SlotGLLM(Protocol):
    """Slot G: optional text LLM under the section 4.5 contract."""

    def run(self, request: LLMRequest) -> LLMResult: ...

    def draft_criteria(self, request: CriteriaDraftRequest) -> CriteriaDraft:
        """Turn the user's goal or rubric into atomic yes/no criteria for the user to
        edit and approve. Never evaluates anything."""
        ...
