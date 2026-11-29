"""Slot A+B BYOK filler-flag ASR adapter tests. The transport is mocked; nothing is networked."""

from __future__ import annotations

import io
import json
import logging
import wave

import pytest

from coach.analyzers.asr_byok import (
    ASRError,
    ASRResponseError,
    ASRTransportError,
    ByokFillerASR,
    ConsentRequiredError,
    HttpRequest,
    MetricsOnlyError,
    MissingKeyError,
    encode_wav,
)
from coach.settings.keys import KeyStore
from coach.slots import AudioClip, SlotABTranscriber

KEY = "sk-test-secret-987"
LEXICON = ["um", "uh", "erm"]
CLIP = AudioClip(samples=tuple([0.0, 0.25, -0.25, 1.5] * 100), sample_rate=16000)

DEEPGRAM_JSON = {
    "results": {
        "channels": [
            {
                "alternatives": [
                    {
                        "transcript": "hello um everyone uh welcome",
                        "words": [
                            {"word": "hello", "start": 0.1, "end": 0.5, "confidence": 0.99},
                            {"word": "um", "start": 0.6, "end": 0.9, "confidence": 0.9},
                            {"word": "everyone", "start": 1.0, "end": 1.5, "confidence": 0.98},
                            {"word": "uh", "start": 1.6, "end": 1.8, "confidence": 0.9},
                            {"word": "welcome", "start": 2.0, "end": 2.4, "confidence": 0.97},
                        ],
                    }
                ]
            }
        ]
    }
}

ASSEMBLY_DONE = {
    "id": "tr_1",
    "status": "completed",
    "words": [
        {"text": "hello", "start": 100, "end": 500, "confidence": 0.99},
        {"text": "Um", "start": 600, "end": 900, "confidence": 0.9},
        {"text": "everyone", "start": 1000, "end": 1500, "confidence": 0.98},
    ],
}


class Recorder:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[HttpRequest] = []

    def __call__(self, request, timeout):
        self.calls.append(request)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def make(provider="deepgram", transport=None, api_key=KEY, **kw):
    args = {
        "lexicon": LEXICON,
        "language": "en",
        "timeout_s": 5,
        "poll_interval_s": 0,
        "max_wait_s": 2,
        "consent": True,
        "sleep": lambda s: None,
        "transport": transport,
    }
    args.update(kw)
    return ByokFillerASR(provider, "model-x", api_key, **args)


def assembly_flow(*statuses):
    polls = [{"id": "tr_1", "status": s} for s in statuses]
    return [{"upload_url": "https://cdn.example/u1"}, {"id": "tr_1", "status": "queued"}, *polls]


# ------------------------------------------------------------- required tests


def test_disabled_in_metrics_only(tmp_path):
    t = Recorder([])
    with pytest.raises(MetricsOnlyError):
        make(transport=t, metrics_only=True)
    store = KeyStore(tmp_path, use_keyring=False)
    store.set_key("asr_api", KEY)
    store.set_metrics_only(True)
    with pytest.raises(MetricsOnlyError):
        make(transport=t, key_store=store, api_key=None)
    # switched on after construction: the call refuses before any request is built
    store.set_metrics_only(False)
    adapter = make(transport=t, key_store=store)
    store.set_metrics_only(True)
    with pytest.raises(MetricsOnlyError):
        adapter.transcribe(CLIP)
    assert t.calls == []


def test_requires_consent_flag(caplog):
    t = Recorder([DEEPGRAM_JSON])
    adapter = make(transport=t, consent=False)
    with caplog.at_level(logging.INFO), pytest.raises(ConsentRequiredError):
        adapter.transcribe(CLIP)
    assert t.calls == []
    assert caplog.records == []
    with pytest.raises(ConsentRequiredError):
        make(transport=t, consent=None).transcribe(CLIP)  # type: ignore[arg-type]


def test_key_not_in_logs(caplog):
    class Boom(Exception):
        pass

    t = Recorder([Boom(f"connection to host failed, header authorization={KEY}")])
    adapter = make(transport=t)
    with caplog.at_level(logging.DEBUG), pytest.raises(ASRTransportError) as ei:
        adapter.transcribe(CLIP)
    assert KEY not in str(ei.value)
    assert KEY not in repr(ei.value)
    assert KEY not in repr(adapter) and KEY not in str(adapter)
    assert KEY not in repr(t.calls[0])
    assert all(KEY not in r.getMessage() for r in caplog.records)
    assert KEY not in caplog.text
    # a transport error that echoes the key is scrubbed too
    t2 = Recorder([ASRTransportError(f"bad token {KEY}")])
    with pytest.raises(ASRTransportError) as e2:
        make(transport=t2).transcribe(CLIP)
    assert KEY not in str(e2.value)


# ------------------------------------------------------------------- extras


def test_deepgram_parsed_with_filler_flags_and_timestamps():
    t = Recorder([DEEPGRAM_JSON])
    adapter = make(transport=t)
    assert isinstance(adapter, SlotABTranscriber)
    tr = adapter.transcribe(CLIP)
    assert [w.text for w in tr.words] == ["hello", "everyone", "welcome"]
    assert [(w.text, w.t0, w.t1) for w in tr.filler_words] == [
        ("um", 0.6, 0.9),
        ("uh", 1.6, 1.8),
    ]
    assert "deepgram/model-x" in tr.engine and "provider_may_shift_results" in tr.engine
    assert "crisperwhisper" not in tr.engine.lower()
    assert adapter.measurement_status == "M2"
    req = t.calls[0]
    assert req.url.startswith("https://api.deepgram.com/v1/listen?")
    assert "filler_words=true" in req.url and "model=model-x" in req.url
    assert req.headers["Authorization"] == f"Token {KEY}"
    assert req.headers["Content-Type"] == "audio/wav"
    assert req.body == encode_wav(CLIP)


def test_assemblyai_polling_flow_parsed():
    t = Recorder([*assembly_flow("queued", "processing"), ASSEMBLY_DONE])
    tr = make("assemblyai", transport=t).transcribe(CLIP)
    assert [w.text for w in tr.words] == ["hello", "everyone"]
    assert [(w.text, w.t0, w.t1) for w in tr.filler_words] == [("um", 0.6, 0.9)]
    assert "assemblyai/model-x" in tr.engine
    methods = [(c.method, c.url.rsplit("/", 1)[-1]) for c in t.calls]
    assert methods == [
        ("POST", "upload"),
        ("POST", "transcript"),
        ("GET", "tr_1"),
        ("GET", "tr_1"),
        ("GET", "tr_1"),
    ]
    sub = json.loads(t.calls[1].body)
    assert sub["disfluencies"] is True and sub["speech_models"] == ["model-x"]
    assert sub["audio_url"] == "https://cdn.example/u1"
    assert t.calls[0].headers["authorization"] == KEY


def test_assemblyai_error_status_and_timeout():
    t = Recorder(assembly_flow("error"))
    with pytest.raises(ASRTransportError):
        make("assemblyai", transport=t).transcribe(CLIP)
    t = Recorder(assembly_flow(*["processing"] * 10))
    with pytest.raises(ASRTransportError, match="in time"):
        make("assemblyai", transport=t, poll_interval_s=1, max_wait_s=2).transcribe(CLIP)


def test_exactly_one_egress_log_line_per_call(caplog):
    t = Recorder([*assembly_flow("processing"), ASSEMBLY_DONE, DEEPGRAM_JSON])
    with caplog.at_level(logging.DEBUG):
        make("assemblyai", transport=t).transcribe(CLIP)
    lines = [r.getMessage() for r in caplog.records]
    assert lines == ["audio sent to assemblyai for filler-flag transcription"]
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        make("deepgram", transport=t).transcribe(CLIP)
    assert [r.getMessage() for r in caplog.records] == [
        "audio sent to deepgram for filler-flag transcription"
    ]


def test_missing_key_is_clear_error(tmp_path):
    t = Recorder([])
    store = KeyStore(tmp_path, use_keyring=False)
    store.set_key("openai", "other-key")  # not metrics-only, but no asr_api key
    adapter = ByokFillerASR(
        "deepgram", "m", None, lexicon=LEXICON, language="en", timeout_s=1,
        poll_interval_s=0, max_wait_s=1, consent=True, key_store=store, transport=t,
    )
    with pytest.raises(MissingKeyError, match="no API key"):
        adapter.transcribe(CLIP)
    assert t.calls == []
    store.set_key("asr_api", KEY)
    t.responses.append(DEEPGRAM_JSON)
    assert adapter.transcribe(CLIP).filler_words


def test_transport_failure_is_module_error():
    t = Recorder([OSError("socket closed")])
    with pytest.raises(ASRTransportError, match="OSError"):
        make(transport=t).transcribe(CLIP)


def test_bad_response_shape_and_provider():
    with pytest.raises(ASRResponseError):
        make(transport=Recorder([{"results": {}}])).transcribe(CLIP)
    with pytest.raises(ASRError, match="unsupported"):
        ByokFillerASR(
            "nope", "m", KEY, lexicon=LEXICON, language="en", timeout_s=1,
            poll_interval_s=0, max_wait_s=1, consent=True,
        )


def test_from_config_has_no_defaults():
    cfg = {
        "asr": {"language": "en"},
        "fillers": {"lexicon": LEXICON},
        "asr_api": {
            "provider": "deepgram", "model": "m", "timeout_s": 3,
            "poll_interval_s": 1, "max_wait_s": 9,
        },
    }
    a = ByokFillerASR.from_config(cfg, KEY, consent=True)
    assert (a.provider, a.timeout_s, a.max_wait_s) == ("deepgram", 3.0, 9.0)
    del cfg["asr_api"]["max_wait_s"]
    with pytest.raises(KeyError):
        ByokFillerASR.from_config(cfg, KEY)


def test_encode_wav_roundtrip():
    with wave.open(io.BytesIO(encode_wav(CLIP))) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        assert w.getnframes() == len(CLIP.samples)
