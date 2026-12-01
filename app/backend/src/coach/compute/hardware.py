"""Hardware detection for the compute settings (OPT-1) and the run sampler (RUN-H).

This is the only place outside the slot adapters that knows about a vendor GPU stack (D6):
pipeline orchestration asks for a ``Hardware`` snapshot and never imports torch or reads
``nvidia-smi`` itself. Identifiers stay coarse on purpose: a device class and a VRAM size,
never a serial number, a driver string, or a machine name.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Any

_GB = 1024**3
_MB = 1024**2
_SMI_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class Hardware:
    cpu_cores: int | None
    cpu_threads: int
    ram_total_mb: int | None
    build: str  # "gpu" (CUDA torch) | "cpu" (CPU torch or no torch)
    gpu_present: bool  # a GPU is visible to the system (even if this build cannot use it)
    gpu_usable: bool  # this build can run models on it
    gpu_vram_mb: int | None
    gpu_reason: str | None  # config key in compute.reasons when the GPU is not usable

    def as_dict(self) -> dict[str, Any]:
        return {
            "cpu_cores": self.cpu_cores,
            "cpu_threads": self.cpu_threads,
            "ram_total_mb": self.ram_total_mb,
            "build": self.build,
            "gpu_present": self.gpu_present,
            "gpu_usable": self.gpu_usable,
            "gpu_vram_mb": self.gpu_vram_mb,
            "gpu_reason": self.gpu_reason,
        }


def _creationflags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def nvidia_smi_path() -> str | None:
    return shutil.which("nvidia-smi")


def _smi_vram_mb() -> int | None:
    exe = nvidia_smi_path()
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=_SMI_TIMEOUT_S,
            creationflags=_creationflags(),
            check=False,
        ).stdout
        first = out.strip().splitlines()[0]
        return int(float(first.strip()))
    except Exception:  # noqa: BLE001 - no counter means "not available"
        return None


def total_ram_mb() -> int | None:
    """Installed memory in MB, or None when it cannot be read."""
    with contextlib.suppress(Exception):
        import psutil

        return int(psutil.virtual_memory().total // _MB)
    if sys.platform == "win32":
        try:
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            m = _Mem()
            m.dwLength = ctypes.sizeof(_Mem)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):  # type: ignore[attr-defined]
                return int(m.ullTotalPhys // _MB)
        except Exception:  # noqa: BLE001
            return None
        return None
    try:
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // _MB)
    except (ValueError, OSError, AttributeError):
        return None


def _cpu_counts() -> tuple[int | None, int]:
    threads = os.cpu_count() or 1
    cores: int | None = None
    try:
        import psutil

        cores = psutil.cpu_count(logical=False)
    except Exception:  # noqa: BLE001
        cores = None
    return cores, threads


def _probe_build() -> tuple[str, bool, int | None]:
    """(build kind, cuda usable, VRAM MB) from torch, which is only imported here."""
    try:
        import torch
    except Exception:  # noqa: BLE001 - no torch: nothing in this install can use a GPU
        return "cpu", False, None
    build = "gpu" if getattr(torch.version, "cuda", None) else "cpu"
    if build == "cpu":
        return "cpu", False, None
    try:
        if not torch.cuda.is_available():
            return "gpu", False, None
        total = torch.cuda.get_device_properties(0).total_memory
        return "gpu", True, int(total // _MB)
    except Exception:  # noqa: BLE001
        return "gpu", False, None


_CACHE: Hardware | None = None
_LOCK = threading.Lock()


def detect_hardware(refresh: bool = False) -> Hardware:
    """Snapshot of this computer; cached, because importing torch is slow."""
    global _CACHE
    with _LOCK:
        if _CACHE is not None and not refresh:
            return _CACHE
        cores, threads = _cpu_counts()
        build, usable, vram = _probe_build()
        present = usable
        reason: str | None = None
        if not usable:
            smi_vram = _smi_vram_mb()
            present = smi_vram is not None
            vram = smi_vram
            reason = "cpu_build" if build == "cpu" and present else "no_gpu"
            if build == "cpu" and not present:
                reason = "no_gpu"
        _CACHE = Hardware(
            cpu_cores=cores,
            cpu_threads=threads,
            ram_total_mb=total_ram_mb(),
            build=build,
            gpu_present=present,
            gpu_usable=usable,
            gpu_vram_mb=vram,
            gpu_reason=reason,
        )
        return _CACHE


def set_cached_hardware(hw: Hardware | None) -> None:
    """Replace (or clear) the cached snapshot; used by tests."""
    global _CACHE
    with _LOCK:
        _CACHE = hw


def gpu_class_label(config: dict[str, Any]) -> str:
    return str(((config.get("compute") or {}).get("gpu_class_label")) or "")


def describe_device(device: str, hw: Hardware, config: dict[str, Any], threads: int | None) -> str:
    """Coarse device class for the run record, e.g. "CPU, 8 threads" or "NVIDIA GPU, 8 GB VRAM"."""
    copy = ((config.get("run_details") or {}).get("copy")) or {}
    if device == "gpu":
        vram_gb = round((hw.gpu_vram_mb or 0) * _MB / _GB)
        return str(copy.get("device_gpu", "")).format(
            name=gpu_class_label(config), vram_gb=vram_gb
        )
    return str(copy.get("device_cpu", "")).format(threads=threads or hw.cpu_threads)
