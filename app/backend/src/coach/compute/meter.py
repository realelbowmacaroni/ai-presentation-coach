"""Run timing (RUN-T) and hardware sampling (RUN-H), kept local.

``RunMeter`` records wall time per progress stage and for the whole run, the AI step attempts
(provider, model, attempts, seconds, outcome; never prompts, transcript text or keys), the
devices actually used per slot, and, when sampling is on, CPU, process memory and GPU numbers
from a background thread at about one sample a second. The sampler only reads counters, so it
never touches a measurement. A counter that is not available is ``None``: never a guess.
"""

from __future__ import annotations

import contextlib
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from coach.compute.hardware import _creationflags, nvidia_smi_path

_MB = 1024**2
AI_OUTCOMES = ("ok", "busy", "no_credit", "bad_key", "error")
_PENDING_MAX = 8
_PENDING_TTL_S = 3600.0
_pending: deque[tuple[float, dict[str, Any]]] = deque(maxlen=_PENDING_MAX)
_pending_lock = threading.Lock()


def outcome_category(reason: str | None) -> str:
    """Map a ``classify_error`` result (or None for success) to ok/busy/no_credit/bad_key/error."""
    if reason is None:
        return "ok"
    return reason if reason in AI_OUTCOMES else "error"


def ai_step(
    step: str,
    provider: str | None,
    model: str | None,
    seconds: list[float],
    outcome: str,
) -> dict[str, Any]:
    """One AI step record. Only coarse facts: no prompt, transcript or key can get in."""
    secs = [round(float(s), 2) for s in seconds] or [0.0]
    return {
        "step": step,
        "provider": str(provider or ""),
        "model": str(model or ""),
        "attempts": len(secs),
        "seconds_per_attempt": secs,
        "outcome": outcome if outcome in AI_OUTCOMES else "error",
    }


def attempt_seconds(llm: Any, elapsed: float) -> list[float]:
    """Seconds of each HTTP attempt when the adapter kept them, else the one measured span."""
    attempts = getattr(llm, "last_attempts", None)
    if isinstance(attempts, list | tuple) and attempts:
        return [float(a.get("seconds", 0.0)) for a in attempts if isinstance(a, dict)] or [elapsed]
    return [float(elapsed)]


def record_pending_ai_step(record: dict[str, Any]) -> None:
    """Keep an AI step that happens before a run exists (Suggest checklist) for the next run."""
    with _pending_lock:
        _pending.append((time.monotonic(), record))


def take_pending_ai_steps() -> list[dict[str, Any]]:
    now = time.monotonic()
    with _pending_lock:
        out = [r for t, r in _pending if now - t <= _PENDING_TTL_S]
        _pending.clear()
    return out


class _Acc:
    """Running mean and peak of one counter."""

    __slots__ = ("n", "peak", "total")

    def __init__(self) -> None:
        self.n = 0
        self.total = 0.0
        self.peak = 0.0

    def add(self, v: float | None) -> None:
        if v is None:
            return
        self.n += 1
        self.total += v
        self.peak = max(self.peak, v)

    def out(self, digits: int = 1) -> dict[str, float] | None:
        if not self.n:
            return None
        return {"mean": round(self.total / self.n, digits), "peak": round(self.peak, digits)}


class _Bucket:
    def __init__(self) -> None:
        self.cpu, self.ram, self.gpu, self.vram = _Acc(), _Acc(), _Acc(), _Acc()
        self.samples = 0

    def add(
        self, cpu: float | None, ram: float | None, gpu: float | None, vram: float | None
    ) -> None:
        self.samples += 1
        self.cpu.add(cpu)
        self.ram.add(ram)
        self.gpu.add(gpu)
        self.vram.add(vram)

    def out(self) -> dict[str, Any]:
        return {
            "samples": self.samples,
            "cpu_percent": self.cpu.out(),
            "ram_mb": self.ram.out(0),
            "gpu_percent": self.gpu.out(),
            "vram_mb": self.vram.out(0),
        }


class _GpuStream:
    """One long-lived ``nvidia-smi -l 1`` process; the latest line is read by the sampler."""

    def __init__(self) -> None:
        self.latest: tuple[float, float] | None = None
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        exe = nvidia_smi_path()
        if not exe:
            return False
        try:
            self._proc = subprocess.Popen(
                [
                    exe,
                    "--query-gpu=utilization.gpu,memory.used",
                    "--format=csv,noheader,nounits",
                    "-l",
                    "1",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                text=True,
                creationflags=_creationflags(),
            )
        except Exception:  # noqa: BLE001
            self._proc = None
            return False
        self._thread = threading.Thread(target=self._read, daemon=True, name="gpu-stream")
        self._thread.start()
        return True

    def _read(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        with contextlib.suppress(Exception):
            for line in proc.stdout:
                parts = line.strip().split(",")
                if len(parts) < 2:
                    continue
                try:
                    self.latest = (float(parts[0]), float(parts[1]))
                except ValueError:
                    continue  # "[N/A]" and similar: leave the counter unavailable

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        with contextlib.suppress(Exception):
            proc.terminate()
            proc.wait(timeout=2)
        with contextlib.suppress(Exception):
            if proc.stdout:
                proc.stdout.close()


Reader = Callable[[], float | None]


def _cpu_reader() -> Reader:
    """System CPU percent since the last call, or None when unavailable."""
    try:
        import psutil

        psutil.cpu_percent(None)  # prime: the first call has no baseline
        return lambda: float(psutil.cpu_percent(None))
    except Exception:  # noqa: BLE001
        return lambda: None


def _ram_reader() -> Reader:
    """This process's resident memory in MB, or None when unavailable."""
    with contextlib.suppress(Exception):
        import psutil

        proc = psutil.Process()
        return lambda: proc.memory_info().rss / _MB
    try:
        import resource  # POSIX only

        scale = 1 if sys.platform == "darwin" else 1024
        return lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale / _MB
    except Exception:  # noqa: BLE001
        return lambda: None


class RunMeter:
    def __init__(
        self,
        sampling: bool = True,
        interval_s: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.sampling = bool(sampling)
        self.interval_s = max(float(interval_s), 0.1)
        self._clock = clock
        self._t0 = clock()
        self._stage: str | None = None
        self._stage_t0 = self._t0
        self._stage_seconds: dict[str, float] = {}
        self._stage_order: list[str] = []
        self._ai: list[dict[str, Any]] = []
        self._devices: dict[str, dict[str, Any]] = {}
        self._fallbacks: list[dict[str, str]] = []
        self._total = _Bucket()
        self._stages: dict[str, _Bucket] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._gpu = _GpuStream()
        self._gpu_on = False
        self._cpu: Reader | None = None
        self._ram: Reader | None = None

    # ------------------------------------------------------------- stage clock

    def stage(self, name: str) -> None:
        """A new stage starts now: close the previous one."""
        now = self._clock()
        with self._lock:
            self._close_stage(now)
            self._stage, self._stage_t0 = name, now
            if name not in self._stage_order:
                self._stage_order.append(name)

    def end_stage(self) -> None:
        """The last stage is over (the run is saving or done)."""
        with self._lock:
            self._close_stage(self._clock())

    def _close_stage(self, now: float) -> None:
        if self._stage is not None:
            self._stage_seconds[self._stage] = (
                self._stage_seconds.get(self._stage, 0.0) + now - self._stage_t0
            )
        self._stage = None

    # --------------------------------------------------------------- recording

    def add_ai_step(self, record: dict[str, Any]) -> None:
        self._ai.append(record)

    def set_device(self, slot: str, record: dict[str, Any]) -> None:
        self._devices[slot] = record

    def device_class(self, slot: str) -> str | None:
        val = (self._devices.get(slot) or {}).get("device_class")
        return str(val) if isinstance(val, str) and val else None

    def add_fallback(self, slot: str, text: str) -> None:
        self._fallbacks.append({"slot": slot, "text": text})

    # ---------------------------------------------------------------- sampling

    def start(self) -> None:
        if not self.sampling or self._thread is not None:
            return
        self._cpu, self._ram = _cpu_reader(), _ram_reader()
        self._gpu_on = self._gpu.start()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="run-sampler")
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            self.sample()

    def sample(self) -> None:
        """Read the counters once and add them to the current stage and the whole run."""
        try:
            cpu = self._cpu() if self._cpu else None
            ram = self._ram() if self._ram else None
            gpu = self._gpu.latest if self._gpu_on else None
            util, vram = gpu if gpu is not None else (None, None)
            with self._lock:
                self._total.add(cpu, ram, util, vram)
                if self._stage is not None:
                    self._stages.setdefault(self._stage, _Bucket()).add(cpu, ram, util, vram)
        except Exception:  # noqa: BLE001 - sampling must never break a run
            return

    def stop(self) -> None:
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2)
            self._thread = None
            self.sample()
        self._gpu.stop()

    # ------------------------------------------------------------------ output

    def run_meta(self, *, pipeline_version: str, config_hash: str) -> dict[str, Any]:
        now = self._clock()
        with self._lock:
            seconds = dict(self._stage_seconds)
            if self._stage is not None:
                seconds[self._stage] = seconds.get(self._stage, 0.0) + now - self._stage_t0
            stages = [
                {
                    "stage": s,
                    "seconds": round(seconds.get(s, 0.0), 2),
                    "hardware": self._stages[s].out() if s in self._stages else None,
                }
                for s in self._stage_order
            ]
            hardware: dict[str, Any] = (
                {
                    "sampled": True,
                    "interval_s": self.interval_s,
                    "gpu_counters": self._gpu_on and self._total.gpu.n > 0,
                    **self._total.out(),
                }
                if self.sampling
                else {"sampled": False}
            )
        return {
            "pipeline_version": pipeline_version,
            "config_hash": config_hash,
            "total_seconds": round(now - self._t0, 2),
            "stages": stages,
            "ai_steps": list(self._ai),
            "devices": dict(self._devices),
            "fallbacks": list(self._fallbacks),
            "hardware": hardware,
        }
