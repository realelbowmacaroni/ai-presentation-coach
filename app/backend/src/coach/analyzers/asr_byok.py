"""Slot A+B alternative (Path A fallback): bring-your-own-key filler-flag ASR API.

Provider-agnostic adapter with two small profiles:

* ``deepgram``: pre-recorded ``POST /v1/listen`` with ``filler_words=true``; raw WAV body.
* ``assemblyai``: ``POST /v2/upload``, ``POST /v2/transcript`` with ``disfluencies`` on,
  then ``GET /v2/transcript/{id}`` until the status is ``completed`` or ``error``.

Neither provider flags a filler itself; both keep um/uh as ordinary words. Fillers are the
words that match the configured lexicon (same rule as the local path).

The audio leaves the device, so the adapter refuses to run (before any audio is encoded or any
request is built) when Metrics-Only mode is on, when the explicit consent flag is not set, or
when no key is available. One egress log line is written per call, naming only the provider.
The key is never logged, never put in errors and never shown by ``repr``. Results differ by
provider and model; nothing here claims accuracy. Like every detector it starts at M2.
Stdlib only; the HTTP call goes through one injectable transport function.
"""

from __future__ import annotations

import io
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from coach.analyzers.asr_local import pick_filler_words
from coach.analyzers.llm_byok import MetricsOnlyError as _LLMMetricsOnlyError
from coach.slots import AudioClip, Transcript, Word

log = logging.getLogger(__name__)

MEASUREMENT_STATUS = "M2"
KEY_PROVIDER = "asr_api"  # slot name in coach.settings.keys.KeyStore
PROVIDERS = ("deepgram", "assemblyai")
RESULTS_NOTE = "provider_may_shift_results"

DEEPGRAM_URL = "https://api.deepgram.com/v1/listen"
ASSEMBLYAI_BASE = "https://api.assemblyai.com"
_REDACTED = "[redacted]"


class ASRError(RuntimeError):
    """Base error. Messages never contain the key, audio content or file paths."""


class MetricsOnlyError(_LLMMetricsOnlyError, ASRError):
    """The adapter was built or called while Metrics-Only mode is on."""


class ConsentRequiredError(ASRError):
    """Audio would leave the device and the consent flag is not set."""


class MissingKeyError(ASRError):
    """No BYOK key was given and none is in the key store."""


class ASRTransportError(ASRError):
    """The provider call failed."""


class ASRResponseError(ASRError):
    """The provider response did not have the documented shape."""


@dataclass(frozen=True)
class HttpRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None = None

    def __repr__(self) -> str:  # headers hold the key
        return f"HttpRequest({self.method} {self.url.split('?')[0]})"


# Transport: (request, timeout_s) -> parsed JSON response.
Transport = Callable[[HttpRequest, float], dict[str, Any]]


def default_transport(request: HttpRequest, timeout: float) -> dict[str, Any]:
    req = urllib.request.Request(
        request.url, data=request.body, headers=request.headers, method=request.method
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise ASRTransportError(f"provider returned HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise ASRTransportError("provider request failed") from None
    if not isinstance(data, dict):
        raise ASRResponseError("unexpected provider response shape")
    return data


def encode_wav(audio: AudioClip) -> bytes:
    """16-bit mono PCM WAV bytes from the normalised clip (in memory, no file)."""
    pcm = bytearray()
    for s in audio.samples:
        v = int(max(-1.0, min(1.0, s)) * 32767)
        pcm += v.to_bytes(2, "little", signed=True)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(audio.sample_rate)
        w.writeframes(bytes(pcm))
    return buf.getvalue()


# ------------------------------------------------------------ provider profiles


def _num(x: Any) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ASRResponseError("unexpected provider response shape")
    return float(x)


def deepgram_request(key: str, wav: bytes, model: str, language: str) -> HttpRequest:
    query = urllib.parse.urlencode(
        {"model": model, "language": language, "filler_words": "true", "punctuate": "false"}
    )
    return HttpRequest(
        "POST",
        f"{DEEPGRAM_URL}?{query}",
        {"Authorization": f"Token {key}", "Content-Type": "audio/wav"},
        wav,
    )


def parse_deepgram(data: dict[str, Any]) -> list[Word]:
    """Words in seconds from ``results.channels[0].alternatives[0].words``."""
    try:
        raw = data["results"]["channels"][0]["alternatives"][0]["words"]
        return [Word(str(w["word"]), _num(w["start"]), _num(w["end"])) for w in raw]
    except (KeyError, IndexError, TypeError):
        raise ASRResponseError("unexpected provider response shape") from None


def parse_assemblyai(data: dict[str, Any]) -> list[Word]:
    """Words from ``words[]``; the provider reports milliseconds."""
    try:
        raw = data["words"]
        return [
            Word(str(w["text"]), _num(w["start"]) / 1000.0, _num(w["end"]) / 1000.0) for w in raw
        ]
    except (KeyError, TypeError):
        raise ASRResponseError("unexpected provider response shape") from None


# ------------------------------------------------------------------ adapter


class ByokFillerASR:
    """Slot A+B alternative (satisfies ``coach.slots.SlotABTranscriber``)."""

    measurement_status = MEASUREMENT_STATUS
    results_note = RESULTS_NOTE

    def __init__(
        self,
        provider: str,
        model: str,
        api_key: str | None = None,
        *,
        lexicon: Sequence[str],
        language: str,
        timeout_s: float,
        poll_interval_s: float,
        max_wait_s: float,
        consent: bool = False,
        metrics_only: bool = False,
        key_store: Any | None = None,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if provider not in PROVIDERS:
            raise ASRError("unsupported provider")
        self.provider = provider
        self.model = model
        self.lexicon = tuple(lexicon)
        self.language = language
        self.timeout_s = float(timeout_s)
        self.poll_interval_s = float(poll_interval_s)
        self.max_wait_s = float(max_wait_s)
        self.consent = consent is True
        self.metrics_only = metrics_only
        self._store = key_store
        self._key = api_key
        self._transport = transport or default_transport
        self._sleep = sleep
        self._check_metrics_only()

    @classmethod
    def from_config(cls, cfg: dict[str, Any], api_key: str | None = None, **kw: Any) -> ByokFillerASR:
        """Read ``asr_api`` (provider, model, timeout_s, poll_interval_s, max_wait_s),
        ``asr.language`` and ``fillers.lexicon``. No defaults: a missing key is a KeyError."""
        section = cfg["asr_api"]
        return cls(
            section["provider"],
            section["model"],
            api_key,
            lexicon=cfg["fillers"]["lexicon"],
            language=cfg["asr"]["language"],
            timeout_s=section["timeout_s"],
            poll_interval_s=section["poll_interval_s"],
            max_wait_s=section["max_wait_s"],
            **kw,
        )

    def __repr__(self) -> str:  # never reveal the key
        return f"ByokFillerASR(provider={self.provider!r}, model={self.model!r})"

    @property
    def engine_name(self) -> str:
        return (
            f"{self.provider}/{self.model} (BYOK filler-flag API; "
            f"{RESULTS_NOTE}: results differ by provider and model)"
        )

    # -------------------------------------------------------------- guards

    def _check_metrics_only(self) -> None:
        on = self.metrics_only or (self._store is not None and self._store.is_metrics_only())
        if on:
            raise MetricsOnlyError("Metrics-Only mode: no external calls")

    def _resolve_key(self) -> str:
        key = self._key or (self._store.get_secret(KEY_PROVIDER) if self._store else None)
        if not key:
            raise MissingKeyError("no API key provided for the speech-to-text provider")
        return key

    def _send(self, key: str, request: HttpRequest) -> dict[str, Any]:
        try:
            return self._transport(request, self.timeout_s)
        except ASRResponseError:
            raise
        except Exception as e:  # noqa: BLE001 - scrub whatever the transport said
            if isinstance(e, ASRTransportError):
                msg = str(e).replace(key, _REDACTED)
            else:
                msg = f"provider request failed ({type(e).__name__})"
            raise ASRTransportError(msg) from None

    # ----------------------------------------------------------- transcribe

    def transcribe(self, audio: AudioClip) -> Transcript:
        self._check_metrics_only()
        if not self.consent:
            raise ConsentRequiredError("consent is required before audio is sent to a provider")
        key = self._resolve_key()
        if not audio.samples or audio.sample_rate <= 0:
            raise ASRError("no audio to transcribe")
        wav = encode_wav(audio)
        log.info("audio sent to %s for filler-flag transcription", self.provider)
        if self.provider == "deepgram":
            words = parse_deepgram(
                self._send(key, deepgram_request(key, wav, self.model, self.language))
            )
        else:
            words = parse_assemblyai(self._assemblyai(key, wav))
        fillers = pick_filler_words(words, self.lexicon)
        filler_keys = {(f.t0, f.t1) for f in fillers}
        spoken = tuple(w for w in words if (w.t0, w.t1) not in filler_keys)
        return Transcript(
            engine=self.engine_name,
            verbatim=True,
            words=spoken,
            filler_words=tuple(fillers),
        )

    def _assemblyai(self, key: str, wav: bytes) -> dict[str, Any]:
        auth = {"authorization": key}
        up = self._send(
            key,
            HttpRequest(
                "POST",
                f"{ASSEMBLYAI_BASE}/v2/upload",
                {**auth, "content-type": "application/octet-stream"},
                wav,
            ),
        )
        audio_url = up.get("upload_url")
        if not isinstance(audio_url, str) or not audio_url:
            raise ASRResponseError("unexpected provider response shape")
        body = json.dumps(
            {
                "audio_url": audio_url,
                "speech_models": [self.model],
                "disfluencies": True,
                "language_code": self.language,
            }
        ).encode("utf-8")
        job = self._send(
            key,
            HttpRequest(
                "POST",
                f"{ASSEMBLYAI_BASE}/v2/transcript",
                {**auth, "content-type": "application/json"},
                body,
            ),
        )
        tid = job.get("id")
        if not isinstance(tid, str) or not tid:
            raise ASRResponseError("unexpected provider response shape")
        poll = HttpRequest("GET", f"{ASSEMBLYAI_BASE}/v2/transcript/{tid}", auth)
        waited = 0.0
        while True:
            res = self._send(key, poll)
            status = res.get("status")
            if status == "completed":
                return res
            if status == "error":
                raise ASRTransportError("provider reported a transcription error")
            if status not in ("queued", "processing"):
                raise ASRResponseError("unexpected provider response shape")
            if waited >= self.max_wait_s:
                raise ASRTransportError("provider did not finish in time")
            self._sleep(self.poll_interval_s)
            waited += self.poll_interval_s
