"""Slot G adapter: bring-your-own-key LLM, provider-agnostic (section 4.5 contract).

Providers: anthropic, openai, gemini, openrouter (plain HTTPS with the user's own
key) and the optional local ``claude`` command-line tool. The model gets the
transcript-derived text, must return strict JSON, and every observation is
checked against the transcript before it is kept. All prose is tagged with the
AI label. Numeric grades are never accepted. In Metrics-Only mode the adapter
refuses to run, before any network or process call. The key and the prompt are
never logged, never put in errors and never stored; only a prompt hash is pinned.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import logging
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from coach.schemas import (
    AI_TAG,
    OBSERVATION_AREAS,
    SHADOW_AREAS,
    ChecklistItem,
    Observation,
    ShadowRating,
)
from coach.slots import CriteriaDraft, CriteriaDraftRequest, LLMRequest, LLMResult

PROVIDERS = ("anthropic", "openai", "gemini", "openrouter", "claude_cli", "codex_cli")
# Reasoning-family OpenAI models accept only the default temperature.
_FIXED_TEMPERATURE_PREFIXES = ("gpt-5", "gpt-6", "o1", "o3", "o4")
_log = logging.getLogger(__name__)
PROVIDER_ALIASES = {"anthropic_api": "anthropic"}
DEFAULTS: dict[str, Any] = {
    "timeout_s": 240,
    "max_tokens": 4000,
    "temperature": 0,
    # Timed transcript and quote checks; mirrors the llm section of thresholds.yaml.
    "transcript_line_words": 12,
    "transcript_pause_s": 1.0,
    "quote_time_tolerance_s": 5.0,
    "quote_min_words": 3,
}
# Overridden by ``llm.retry`` in thresholds.yaml.
RETRY_DEFAULTS: dict[str, Any] = {"attempts": 3, "base_delay_s": 1.0, "max_total_wait_s": 15.0}
ALLOWED_TOP_KEYS = {"observations", "shadow_ratings", "checklist", "ai_tag"}

BANNED_RE = re.compile(
    r"\b(good|bad|poor|excellent|terrible|weak|ideal|optimal|grade|graded)\b"
    r"|too (fast|slow)|aim for|should speak at"
    r"|\b\d+(\.\d+)?\s*(-\s*\d+\s*)?(wpm|words per minute)\b"
    r"|\b\d+(\.\d+)?\s*/\s*(4|5|10|100)\b",
    re.IGNORECASE,
)
_TIME_MARK = re.compile(r"\[\d+(?:\.\d+)?\]")
_TIMED_LINE = re.compile(r"^\[(\d+(?:\.\d+)?)\][ \t]*(.*)$")

# Transport: (url, headers, json_body, timeout_s) -> parsed JSON response.
Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


class LLMError(RuntimeError):
    """Base error. Messages never contain the key or prompt content."""


class MetricsOnlyError(LLMError):
    """Slot G was called while Metrics-Only mode is on."""


class LLMOutputError(LLMError):
    """The model output is not valid strict JSON for the section 4.5 contract."""


class LLMTransportError(LLMError):
    """The provider call failed.

    ``status`` is the HTTP status when there was one, ``quota`` is True when the provider
    said the account is out of credit (as opposed to a rate limit) and ``retry_after`` is
    the provider's wait hint in seconds. None of these carry the key or the response body.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        quota: bool = False,
        retry_after: float | None = None,
        transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.quota = quota
        self.retry_after = retry_after
        self.transient = transient


class LLMCliUnavailableError(LLMTransportError):
    """The local command-line tool is missing or not signed in."""


# Failure classes shown to the speaker (copy lives in thresholds.yaml).
REASON_BUSY = "provider_busy"
REASON_NO_CREDIT = "out_of_credit"
REASON_BAD_KEY = "bad_key"
REASON_CLI = "cli_unavailable"
REASON_OTHER = "provider_error"
TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
_QUOTA_MARKERS = ("insufficient_quota", "credit_balance", "billing", "no credits", "out of credit")


def is_transient(exc: BaseException) -> bool:
    """True when trying again (or another model) may help."""
    if not isinstance(exc, LLMTransportError) or exc.quota:
        return False
    if exc.status is None:
        return exc.transient
    return exc.status in TRANSIENT_STATUSES


def classify_error(exc: BaseException) -> str:
    """Map an exception to one of the failure classes. Never inspects key or body."""
    if isinstance(exc, LLMCliUnavailableError):
        return REASON_CLI
    if isinstance(exc, LLMTransportError):
        if exc.quota or exc.status == 402:
            return REASON_NO_CREDIT
        if exc.status in (401, 403):
            return REASON_BAD_KEY
        if is_transient(exc):
            return REASON_BUSY
    return REASON_OTHER


# ------------------------------------------------------------------- prompt


def _norm(s: str) -> str:
    s = re.sub(r"[‘’]", "'", s or "")
    s = _TIME_MARK.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def build_timed_transcript(
    words: Any,
    line_words: int = DEFAULTS["transcript_line_words"],
    pause_s: float = DEFAULTS["transcript_pause_s"],
) -> str:
    """Short lines, each starting with ``[start seconds]`` taken from the word timestamps.

    A new line starts after ``line_words`` words or at a pause of ``pause_s`` seconds or more
    between two words. ``words`` is a sequence of objects with ``text``, ``t0`` and ``t1``.
    """
    lines: list[str] = []
    cur: list[str] = []
    start = 0.0
    prev_end = 0.0
    for w in words:
        if cur and (len(cur) >= max(1, int(line_words)) or w.t0 - prev_end >= pause_s):
            lines.append(f"[{start:.1f}] " + " ".join(cur))
            cur = []
        if not cur:
            start = w.t0
        cur.append(w.text)
        prev_end = w.t1
    if cur:
        lines.append(f"[{start:.1f}] " + " ".join(cur))
    return "\n".join(lines)


def _timed_lines(transcript: str) -> list[tuple[float, str]]:
    """Parse ``[t] text`` lines back out of a timed transcript (empty if it has no times)."""
    out: list[tuple[float, str]] = []
    for line in transcript.splitlines():
        m = _TIMED_LINE.match(line.strip())
        if m:
            out.append((float(m.group(1)), _norm(m.group(2))))
    return out


def _quote_spans(
    lines: list[tuple[float, str]], quote: str, duration_s: float
) -> list[tuple[float, float]]:
    """Time spans where ``quote`` occurs. A span runs from the start time of the line the
    quote begins in to the start time of the line after the line it ends in (or the end of
    the talk for the last line). This is a line-level approximation of the word timeline."""
    full = ""
    starts: list[int] = []  # character offset where each line begins in ``full``
    for _, text in lines:
        starts.append(len(full))
        full += text + " "
    spans: list[tuple[float, float]] = []
    pos = full.find(quote)
    while pos != -1:
        a = bisect.bisect_right(starts, pos) - 1
        b = bisect.bisect_right(starts, pos + len(quote) - 1) - 1
        t0 = lines[a][0]
        t1 = lines[b + 1][0] if b + 1 < len(lines) else max(duration_s, lines[b][0])
        spans.append((t0, t1))
        pos = full.find(quote, pos + 1)
    return spans


def _time_matches(
    spans: list[tuple[float, float]], t_start: float, t_end: float, tol: float
) -> bool:
    """True if the cited range is within ``tol`` seconds of any span (0 gap when overlapping)."""
    return any(t_start <= s1 + tol and t_end >= s0 - tol for s0, s1 in spans)


def build_prompt(request: LLMRequest, quote_min_words: int = DEFAULTS["quote_min_words"]) -> str:
    dur = request.duration_s
    areas = ", ".join(OBSERVATION_AREAS)
    dims = ", ".join(SHADOW_AREAS)
    slides = [
        {"index": s.index, "t_start": s.t_start, "t_end": s.t_end} for s in request.slide_timeline
    ]
    crit = (
        "\n- checklist: for each criterion below, an object with criterion (copied exactly), "
        "met (true or false) and claim_timestamps (seconds that support it).\n"
        "CRITERIA: " + json.dumps(list(request.criteria), ensure_ascii=False)
        if request.criteria
        else ""
    )
    return f"""You write short, descriptive observations about a practice talk for the speaker. \
You are NOT grading it.
Duration: {dur} seconds.

RULES (strict):
- The transcript is machine-generated by speech recognition and may contain recognition errors. \
Odd, ungrammatical or nonsensical phrases are probably recognition mistakes: never treat them as \
the speaker's word choice, and never criticise them. If a phrase looks wrong, skip it.
- Use ONLY the transcript, metrics summaries and slide timeline below. Do not invent numbers, \
metrics or quotes.
- Every observation cites t_start and t_end in seconds, both between 0 and {dur}, and a "quote" \
copied verbatim from the transcript, at least {quote_min_words} words long and taken from \
the line(s) at the time you cite.
- Describe what happened, then, if relevant, the research context, then leave the choice to the \
speaker.
- Never use the words good, bad, poor, excellent, terrible, weak, ideal or optimal. Never say too \
fast or too slow. No targets such as "aim for" or "N WPM". No pass/fail, no numeric grades, no \
overall score.
- Observation areas: {areas}.
- Give 4 to 8 observations.
- shadow_ratings: an integer "score" 0-4 with an "area" for each of: {dims} (never shown to the \
speaker). Never rate word_choice or persuasion.{crit}
- Return ONLY a JSON object with keys "observations" and "shadow_ratings"\
{' and "checklist"' if request.criteria else ""}. No markdown.

TRANSCRIPT (each line starts with [seconds], the time its first word is spoken):
{request.transcript}

METRICS SUMMARIES:
{json.dumps(request.metrics, ensure_ascii=False, default=str)}

SLIDE TIMELINE:
{json.dumps(slides, ensure_ascii=False)}
"""


def build_criteria_prompt(request: CriteriaDraftRequest) -> str:
    return f"""You turn a speaker's goal or rubric into a short checklist of yes/no criteria that the speaker will edit and approve before anything is evaluated. You are NOT evaluating a talk.

RULES (strict):
- Each criterion is ONE atomic, checkable yes/no statement about what the speaker did, for example "Opens with a question". Derive it only from the goal text below; do not add topics it does not mention.
- No scores, ratings, numbers used as targets, or pass/fail wording. Never use the words good, bad, poor, excellent, terrible, weak, ideal, optimal or grade.
- At most {request.max_items} criteria, each at most {request.max_chars_per_item} characters.
- Return ONLY a JSON object of the form {{"criteria": ["...", "..."]}}. No markdown.

GOAL:
{request.goal}
"""


# --------------------------------------------------------------- validation


def extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    try:
        data = json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise LLMOutputError("model output is not JSON") from None
        try:
            data = json.loads(m.group(0))
        except ValueError:
            raise LLMOutputError("model output is not valid JSON") from None
    if not isinstance(data, dict):
        raise LLMOutputError("model output is not a JSON object")
    return data


def validate_output(
    raw: dict[str, Any],
    request: LLMRequest,
    *,
    time_tolerance_s: float = DEFAULTS["quote_time_tolerance_s"],
    quote_min_words: int = DEFAULTS["quote_min_words"],
) -> tuple[dict[str, Any], list[str]]:
    """Return (section 4.5 payload, dropped reason codes). Raises LLMOutputError if the
    top-level shape is wrong or a numeric grade is present.

    Drop codes: ``quote_too_short`` (fewer than ``quote_min_words`` words),
    ``quote_not_in_transcript`` and ``time_mismatch`` (the cited range is more than
    ``time_tolerance_s`` from every place the quote occurs; checked only when the
    transcript carries ``[seconds]`` line prefixes)."""
    extra = set(raw) - ALLOWED_TOP_KEYS
    if extra:
        raise LLMOutputError("unexpected top-level keys (numeric grades are not accepted)")
    if not isinstance(raw.get("observations", []), list) or not isinstance(
        raw.get("shadow_ratings", []), list
    ):
        raise LLMOutputError("observations and shadow_ratings must be arrays")

    transcript = _norm(request.transcript)
    timed = _timed_lines(request.transcript)
    dur = request.duration_s
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for o in raw.get("observations", []):
        if isinstance(o, dict) and "text" not in o:
            # Some providers name the prose field differently; accept the common aliases.
            for alias in ("observation", "note", "comment"):
                if isinstance(o.get(alias), str):
                    o = {**{k: v for k, v in o.items() if k != alias}, "text": o[alias]}
                    break
        try:
            obs = Observation.model_validate(o)
        except ValidationError:
            dropped.append("malformed")
            continue
        if dur > 0 and obs.t_end > dur:
            dropped.append("time_outside_talk")
        elif len(_norm(obs.quote).split()) < quote_min_words:
            dropped.append("quote_too_short")
        elif _norm(obs.quote) not in transcript:
            dropped.append("quote_not_in_transcript")
        elif timed and not _time_matches(
            _quote_spans(timed, _norm(obs.quote), dur), obs.t_start, obs.t_end, time_tolerance_s
        ):
            dropped.append("time_mismatch")
        elif BANNED_RE.search(obs.text):
            dropped.append("banned_wording")
        else:
            kept.append(obs.model_dump())

    shadow: list[dict[str, Any]] = []
    for r in raw.get("shadow_ratings", []):
        try:
            rating = ShadowRating.model_validate(r)
        except ValidationError:
            dropped.append("shadow_rating_invalid")
            continue
        shadow.append(rating.model_dump())

    checklist: list[dict[str, Any]] = []
    for c in raw.get("checklist", []) or []:
        try:
            item = ChecklistItem.model_validate(c)
        except ValidationError:
            dropped.append("checklist_invalid")
            continue
        if item.criterion in request.criteria:
            checklist.append(item.model_dump())
        else:
            dropped.append("checklist_unknown_criterion")

    payload = {
        "ai_tag": AI_TAG,
        "observations": kept,
        "shadow_ratings": shadow,
        "checklist": checklist,
    }
    return payload, dropped


def validate_criteria(obj: Any, request: CriteriaDraftRequest) -> tuple[str, ...]:
    """Keep only clean, unique, in-limit criteria. Raises LLMOutputError if none survive."""
    if not isinstance(obj, dict) or not isinstance(obj.get("criteria"), list):
        raise LLMOutputError("criteria output must be an object with a criteria array")
    kept: list[str] = []
    seen: set[str] = set()
    for item in obj["criteria"]:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text or len(text) > request.max_chars_per_item or BANNED_RE.search(text):
            continue
        folded = text.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        kept.append(text)
    kept = kept[: request.max_items]
    if not kept:
        raise LLMOutputError("no usable criteria in model output")
    return tuple(kept)


# ---------------------------------------------------------------- providers


def default_transport(
    url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        quota = False
        if e.code in (402, 429):
            try:  # only a few marker words are looked for; the body is never kept
                head = e.read(4096).decode("utf-8", "ignore").lower()
                quota = any(m in head for m in _QUOTA_MARKERS)
            except Exception:  # noqa: BLE001
                quota = False
        retry_after: float | None = None
        try:
            raw = e.headers.get("Retry-After") if e.headers else None
            retry_after = float(raw) if raw is not None else None
        except (TypeError, ValueError):
            retry_after = None
        raise LLMTransportError(
            f"provider returned HTTP {e.code}",
            status=e.code,
            quota=quota,
            retry_after=retry_after,
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LLMTransportError("provider request failed", transient=True) from None
    except ValueError:
        raise LLMTransportError("provider request failed") from None


def _build_http(
    provider: str, model: str, key: str, prompt: str, p: dict[str, Any]
) -> tuple[str, dict[str, str], dict[str, Any]]:
    json_hdr = {"content-type": "application/json"}
    if provider == "anthropic":
        return (
            "https://api.anthropic.com/v1/messages",
            {**json_hdr, "x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": model,
                "max_tokens": p["max_tokens"],
                "temperature": p["temperature"],
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    if provider in ("openai", "openrouter"):
        url = (
            "https://api.openai.com/v1/chat/completions"
            if provider == "openai"
            else "https://openrouter.ai/api/v1/chat/completions"
        )
        return (
            url,
            {**json_hdr, "authorization": f"Bearer {key}"},
            {
                "model": model,
                **(
                    {}
                    if provider == "openai" and model.startswith(_FIXED_TEMPERATURE_PREFIXES)
                    else {"temperature": p["temperature"]}
                ),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    if provider == "gemini":
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {**json_hdr, "x-goog-api-key": key},
            {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": p["temperature"],
                    "maxOutputTokens": p["max_tokens"],
                    "responseMimeType": "application/json",
                },
            },
        )
    raise LLMError("unknown provider")


def _response_text(provider: str, data: dict[str, Any]) -> str:
    try:
        if provider == "anthropic":
            return "".join(b.get("text", "") for b in data["content"])
        if provider in ("openai", "openrouter"):
            return data["choices"][0]["message"]["content"]
        if provider == "gemini":
            return "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError, AttributeError):
        raise LLMOutputError("unexpected provider response shape") from None
    raise LLMError("unknown provider")


def _run_claude_cli(prompt: str, model: str, timeout: float) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise LLMTransportError("local claude command not found")
    cmd = [exe, "-p", "--output-format", "json", "--model", model, "--tools", "",
           "--no-session-persistence"]
    try:
        p = subprocess.run(
            cmd, check=False, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired):
        raise LLMTransportError("local claude command failed") from None
    if p.returncode != 0:
        raise LLMTransportError(f"local claude command exited {p.returncode}")
    try:
        env = json.loads(p.stdout)
    except ValueError:
        raise LLMOutputError("local claude output is not JSON") from None
    if env.get("is_error"):
        raise LLMTransportError("local claude command reported an error")
    if isinstance(env.get("structured_output"), dict):
        return json.dumps(env["structured_output"])
    return str(env.get("result") or "")


_CLI_SIGNIN_MARKERS = ("not logged in", "log in", "login", "not signed in", "sign in", "unauthorized")


def _run_codex_cli(prompt: str, model: str, timeout: float) -> str:
    """GPT through the local Codex CLI (the user's own ChatGPT sign-in), read-only
    sandbox, no repository access. Returns the final message text."""
    exe = shutil.which("codex")
    if not exe:
        raise LLMCliUnavailableError("local codex command not found")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "last.txt"
        cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only",
               "--output-last-message", str(out), "-C", tmp]
        if model:
            cmd += ["--model", model]
        cmd.append("-")  # prompt on stdin
        try:
            p = subprocess.run(
                cmd, check=False, input=prompt, capture_output=True, text=True,
                encoding="utf-8", timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise LLMTransportError("local codex command failed") from None
        if p.returncode != 0 or not out.is_file():
            _log.warning("codex exited %s", p.returncode)  # never stderr: it can echo the prompt
            low = (p.stderr or "").lower()
            if any(m in low for m in _CLI_SIGNIN_MARKERS):
                raise LLMCliUnavailableError("local codex command is not signed in")
            raise LLMTransportError(f"local codex command exited {p.returncode}")
        return out.read_text(encoding="utf-8")


# ------------------------------------------------------------------ adapter


class ByokLLM:
    """Slot G implementation (``coach.slots.SlotGLLM``)."""

    def __init__(
        self,
        provider: str,
        model: str,
        api_key: str | None = None,
        *,
        prompt_version: str = "",
        criteria_prompt_version: str = "",
        metrics_only: bool = False,
        params: dict[str, Any] | None = None,
        transport: Transport | None = None,
        cli_runner: Callable[[str, str, float], str] | None = None,
        fallback_model: str | None = None,
        retry: dict[str, Any] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        provider = PROVIDER_ALIASES.get(provider, provider)
        if provider not in PROVIDERS:
            raise LLMError("unsupported provider")
        self.provider = provider
        self.model = model
        self.prompt_version = prompt_version
        self.criteria_prompt_version = criteria_prompt_version
        self.metrics_only = metrics_only
        self.params = {**DEFAULTS, **(params or {})}
        self._key = api_key
        self.fallback_model = fallback_model or None
        self.retry = {**RETRY_DEFAULTS, **(retry or {})}
        self._sleep = sleep or time.sleep
        self.answered_model = model  # the model that actually answered the last call
        self._transport = transport or default_transport
        self._cli = cli_runner or _run_claude_cli
        self._codex = cli_runner or _run_codex_cli

    @classmethod
    def from_config(
        cls, cfg: dict[str, Any], api_key: str | None = None, **kw: Any
    ) -> ByokLLM:
        section = cfg.get("llm") or {}
        params = {
            k: section[k]
            for k in ("timeout_s", "quote_time_tolerance_s", "quote_min_words")
            if k in section
        }
        prov = section.get("provider", "gemini")
        entry = (section.get("providers") or {}).get(prov) or {}
        kw.setdefault("fallback_model", entry.get("fallback_model"))
        kw.setdefault("retry", section.get("retry"))
        return cls(
            prov,
            section.get("model", ""),
            api_key,
            prompt_version=str(section.get("prompt_version", "")),
            criteria_prompt_version=str((cfg.get("criteria") or {}).get("draft_prompt_version", "")),
            params=params,
            **kw,
        )

    def __repr__(self) -> str:  # never reveal the key
        return f"ByokLLM(provider={self.provider!r}, model={self.model!r})"

    def _complete(self, prompt: str) -> str:
        """Send one prompt through the configured provider and return the raw text."""
        timeout = float(self.params["timeout_s"])
        if self.provider == "claude_cli":
            return self._cli(prompt, self.model, timeout)
        if self.provider == "codex_cli":
            return self._codex(prompt, self.model, timeout)
        if not self._key:
            raise LLMError("no API key provided")
        try:
            text = self._http_with_retry(self.model, prompt, timeout)
            self.answered_model = self.model
            return text
        except LLMTransportError as exc:
            fb = self.fallback_model
            if fb and fb != self.model and is_transient(exc):
                _log.info("llm primary model busy; trying fallback provider=%s", self.provider)
                try:
                    text = self._http_with_retry(fb, prompt, timeout, attempts=1)
                except LLMTransportError as exc2:
                    self._log_failure(fb, exc2)
                    raise
                self.answered_model = fb
                return text
            self._log_failure(self.model, exc)
            raise

    def _log_failure(self, model: str, exc: LLMTransportError) -> None:
        """One warning per final failure: provider, model, status and class only."""
        _log.warning(
            "llm call failed provider=%s model=%s status=%s reason=%s",
            self.provider,
            model,
            exc.status if exc.status is not None else "none",
            classify_error(exc),
        )

    def _http_with_retry(
        self, model: str, prompt: str, timeout: float, attempts: int | None = None
    ) -> str:
        assert self._key is not None
        url, headers, body = _build_http(self.provider, model, self._key, prompt, self.params)
        total = int(attempts if attempts is not None else self.retry["attempts"])
        base = float(self.retry["base_delay_s"])
        cap = float(self.retry["max_total_wait_s"])
        waited = 0.0
        for n in range(max(total, 1)):
            try:
                return _response_text(self.provider, self._transport(url, headers, body, timeout))
            except LLMTransportError as exc:
                if not is_transient(exc) or n + 1 >= total:
                    raise
                delay = base * (2**n)
                if exc.retry_after is not None:
                    delay = max(delay, exc.retry_after)
                delay = min(delay, cap - waited)
                if delay <= 0:
                    raise
                self._sleep(delay)
                waited += delay
        raise LLMTransportError("provider request failed")  # pragma: no cover

    def run(self, request: LLMRequest) -> LLMResult:
        if self.metrics_only:
            raise MetricsOnlyError("Metrics-Only mode: no external calls")
        prompt = build_prompt(request, int(self.params["quote_min_words"]))
        timeout = float(self.params["timeout_s"])
        text = self._complete(prompt)
        payload, dropped = validate_output(
            extract_json(text),
            request,
            time_tolerance_s=float(self.params["quote_time_tolerance_s"]),
            quote_min_words=int(self.params["quote_min_words"]),
        )
        return LLMResult(
            payload=payload,
            model=self.answered_model,
            prompt_version=self.prompt_version,
            params={
                "provider": self.provider,
                "temperature": self.params["temperature"],
                "max_tokens": self.params["max_tokens"],
                "timeout_s": timeout,
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "dropped": dropped,
            },
        )

    def draft_criteria(self, request: CriteriaDraftRequest) -> CriteriaDraft:
        if self.metrics_only:
            raise MetricsOnlyError("Metrics-Only mode: no external calls")
        prompt = build_criteria_prompt(request)
        text = self._complete(prompt)
        raw = extract_json(text)
        criteria = validate_criteria(raw, request)
        offered = raw["criteria"]
        return CriteriaDraft(
            criteria=criteria,
            model=self.answered_model,
            prompt_version=self.criteria_prompt_version,
            params={
                "provider": self.provider,
                "temperature": self.params["temperature"],
                "max_tokens": self.params["max_tokens"],
                "timeout_s": float(self.params["timeout_s"]),
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "dropped": len(offered) - len(criteria),
            },
        )
