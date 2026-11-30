"""Deterministic fake adapters, one per slot. No model weights, no randomness."""

from __future__ import annotations

from coach.slots import (
    AudioClip,
    ClipLabel,
    ClipRef,
    CriteriaDraft,
    CriteriaDraftRequest,
    DemuxResult,
    FrameRef,
    LandmarkTrack,
    LLMRequest,
    LLMResult,
    PitchTrack,
    PoseSample,
    SlideDeck,
    SlideMetric,
    SlideSpan,
    SlideSync,
    Transcript,
    Word,
)

FAKE_WORDS = ("hello", "um", "everyone", "uh", "welcome", "to", "the", "talk")
FILLERS = frozenset({"um", "uh"})


class FakeDemuxer:
    def __init__(self, duration_s: float = 8.0, sample_rate: int = 100, fps: float = 5.0):
        self.duration_s = duration_s
        self.sample_rate = sample_rate
        self.fps = fps

    def demux(self, media_path: str) -> DemuxResult:
        n = int(self.duration_s * self.sample_rate)
        audio = AudioClip(samples=tuple(0.0 for _ in range(n)), sample_rate=self.sample_rate)
        frames = tuple(FrameRef(t=i / self.fps, index=i) for i in range(int(self.duration_s * self.fps)))
        return DemuxResult(audio=audio, frames=frames, duration_s=self.duration_s, frame_fps=self.fps)


class FakeTranscriber:
    def transcribe(self, audio: AudioClip) -> Transcript:
        words = tuple(Word(w, float(i), i + 0.5) for i, w in enumerate(FAKE_WORDS))
        return Transcript(
            engine="fake-crisperwhisper (verbatim)",
            verbatim=True,
            words=words,
            filler_words=tuple(w for w in words if w.text in FILLERS),
        )


class FakeProsody:
    def analyze(self, audio: AudioClip) -> PitchTrack:
        n = 10
        return PitchTrack(
            times=tuple(i * 0.5 for i in range(n)),
            semitones=tuple((i % 3) - 1.0 for i in range(n)),
        )


class FakePose:
    def track(self, frames: tuple[FrameRef, ...]) -> LandmarkTrack:
        samples = tuple(
            PoseSample(
                t=f.t,
                person_detected=True,
                left_wrist=(0.3, 0.5),
                right_wrist=(0.7, 0.5),
                shoulder_width=0.4,
            )
            for f in frames
        )
        return LandmarkTrack(samples=samples, framing_ok=True)


class FakeSlides:
    def analyze(self, pdf_path: str) -> SlideDeck:
        texts = ("introduction to the talk", "main point and evidence")
        return SlideDeck(
            slides=tuple(SlideMetric(i + 1, t, len(t.split())) for i, t in enumerate(texts))
        )


class FakeSync:
    def sync(self, deck: SlideDeck, transcript: Transcript) -> SlideSync:
        spans = tuple(
            SlideSpan(index=s.index, t_start=4.0 * i, t_end=4.0 * (i + 1), reading_overlap=0.25)
            for i, s in enumerate(deck.slides)
        )
        return SlideSync(spans=spans)


class FakeClassifier:
    def classify(self, clips: tuple[ClipRef, ...]) -> tuple[ClipLabel, ...]:
        return tuple(ClipLabel(c.t_start, c.t_end, "other", 0.5) for c in clips)


class FakeLLM:
    def run(self, request: LLMRequest) -> LLMResult:
        payload = {
            "ai_tag": "AI-written, unvalidated",
            "observations": [],
            "shadow_ratings": [],
            "checklist": [],
        }
        return LLMResult(
            payload=payload, model="fake-llm", prompt_version="fake-0", params={"temperature": 0}
        )

    def draft_criteria(self, request: CriteriaDraftRequest) -> CriteriaDraft:
        pieces = [p.strip() for p in request.goal.replace("\n", ".").split(".") if p.strip()]
        items = tuple(
            f"Speaker addresses: {p}"[: request.max_chars_per_item] for p in pieces[:2]
        ) or ("Speaker states a purpose",)
        return CriteriaDraft(
            criteria=items[: request.max_items],
            model="fake-llm",
            prompt_version="fake-crit-0",
            params={"temperature": 0},
        )
