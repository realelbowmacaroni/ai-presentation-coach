"""Context-aware "What We Did Not Assess" manifest.

Lists every metric family that was not assessed in this run, each with a
plain-English reason. The reason copy lives in the config under
``copy.not_assessed`` (key -> text); this module only decides which keys apply.
A copy template may use ``{metric}``, ``{reason}`` and ``{provider}`` placeholders.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

# Never assessed, in every run.
ALWAYS_EXCLUDED = (
    "overall_grade",
    "emotion_inference",
    "identity_inference",
    "persuasion_word_choice",
)

NO_VIDEO = "no_video"
FRAMING_SKIP_B1 = "framing_skip_b1"
NO_PDF_TRACK_A = "no_pdf_track_a"
NO_PDF_TRACK_B = "no_pdf_track_b"
VOICE_ONLY_SLIDES = "voice_only_slides"
SPEECH_ONLY_OVERRIDE = "speech_only_override"
D2_AUTO_SYNC_UNAVAILABLE = "d2_auto_sync_unavailable"
METRICS_ONLY_LLM_OFF = "metrics_only_llm_off"
LLM_NO_KEY = "llm_no_key"
S3_UNAVAILABLE = "s3_unavailable"
S3_DISCOURSE_MARKERS = "s3_discourse_markers"
BLOCKED_DETECTOR = "blocked_detector"
ANALYZER_FAILED = "analyzer_failed"
PLUGIN_DISABLED = "plugin_disabled"
LLM_PROVIDER_BUSY = "llm_provider_busy"
LLM_OUT_OF_CREDIT = "llm_out_of_credit"
LLM_BAD_KEY = "llm_bad_key"
LLM_CLI_UNAVAILABLE = "llm_cli_unavailable"


@dataclass(frozen=True)
class Exclusion:
    """An exclusion reported by an analyzer or the pipeline (e.g. a framing-gate
    skip of B1, a voice-only skip of slide metrics, a failed analyzer)."""

    key: str
    metric: str | None = None
    reason: str | None = None
    provider: str | None = None  # label of the AI provider, for ``{provider}`` in the copy


@dataclass(frozen=True)
class ManifestEntry:
    key: str
    text: str
    metric: str | None = None


def _render(copy: Mapping[str, Any], ex: Exclusion) -> str:
    # A metric-specific override (e.g. ``analyzer_failed_G``) wins over the generic copy.
    template = copy.get(f"{ex.key}_{ex.metric}") if ex.metric else None
    template = template or copy.get(ex.key)
    if not template:
        # No copy configured for this key: show the id so nothing is hidden.
        return " ".join(p for p in (ex.key, ex.metric, ex.reason) if p)
    return str(template).format(
        metric=ex.metric or "", reason=ex.reason or "", provider=ex.provider or ""
    ).strip()


def manifest_entries(
    config: Mapping[str, Any],
    *,
    has_video: bool = True,
    has_pdf: bool = True,
    voice_only: bool = False,
    speech_only: bool = False,
    framing_ok: bool = True,
    framing_skip_reason: str | None = None,
    metrics_only: bool = False,
    s3_available: bool = True,
    blocked_metrics: Iterable[str] = (),
    exclusions: Iterable[Exclusion | str | tuple[str, str]] = (),
) -> list[ManifestEntry]:
    copy = ((config.get("copy") or {}).get("not_assessed")) or {}
    items: list[Exclusion] = [Exclusion(k) for k in ALWAYS_EXCLUDED]

    if speech_only:
        # Props / Demo / Mixed override: speech only, no visual grading.
        items.append(Exclusion(SPEECH_ONLY_OVERRIDE))
    else:
        if not has_video:
            items.append(Exclusion(NO_VIDEO, "B1"))
        elif not framing_ok:
            items.append(Exclusion(FRAMING_SKIP_B1, "B1", framing_skip_reason))
        if voice_only:
            items.append(Exclusion(VOICE_ONLY_SLIDES, "D1"))
        elif not has_pdf:
            items.append(Exclusion(NO_PDF_TRACK_A, "D1"))
            items.append(Exclusion(NO_PDF_TRACK_B, "D2"))
    if metrics_only:
        items.append(Exclusion(METRICS_ONLY_LLM_OFF, "G"))
    if not s3_available:
        items.append(Exclusion(S3_UNAVAILABLE, "S3"))
    blocked = tuple(blocked_metrics)
    items.extend(Exclusion(BLOCKED_DETECTOR, m) for m in blocked if m != "S3" or s3_available)
    normalised: list[Exclusion] = []
    for ex in exclusions:
        if isinstance(ex, str):
            ex = Exclusion(ex)
        elif isinstance(ex, tuple):
            ex = Exclusion(*ex)
        normalised.append(ex)
    # S3 ran and produced a count (available, not blocked, not failed): say what
    # the count does not cover.
    s3_failed = any(e.key == ANALYZER_FAILED and e.metric == "S3" for e in normalised)
    if s3_available and "S3" not in blocked and not s3_failed:
        items.append(Exclusion(S3_DISCOURSE_MARKERS, "S3"))
    items.extend(normalised)

    seen: set[tuple[str, str | None]] = set()
    out: list[ManifestEntry] = []
    for ex in items:
        ident = (ex.key, ex.metric)
        if ident in seen:
            continue
        seen.add(ident)
        out.append(ManifestEntry(ex.key, _render(copy, ex), ex.metric))
    return out


def build_manifest(config: Mapping[str, Any], **context: Any) -> list[str]:
    """Return the plain-English "What We Did Not Assess" lines. Never empty."""
    return [e.text for e in manifest_entries(config, **context)]
