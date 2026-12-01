"""Hardware allocation router (OPT-1): detected hardware, modes, per-slot devices, limits.

Settings are saved with the other settings (they survive a restart like Metrics-Only) and apply
to the next run. A running job is never moved: the pipeline reads them once, when it starts.
All words come from ``compute`` in thresholds.yaml (D5). Nothing here leaves the computer.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from coach.compute import (
    default_settings,
    detect_hardware,
    normalise,
    recommend_hint,
    resolve,
)
from coach.compute.hardware import Hardware
from coach.compute.plan import slot_gpu_state, slot_ids, slot_last_run
from coach.config import load_config

router = APIRouter()
_MB_PER_GB = 1024


class ComputeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str
    slots: dict[str, str] | None = None
    cpu_threads: int = 0
    vram_headroom_mb: int = 0
    sampling: bool = True


def _store(request: Request) -> Any:
    return getattr(request.app.state, "key_store", None)


def _saved(request: Request) -> dict[str, Any] | None:
    fn = getattr(_store(request), "saved_compute", None)
    try:
        return fn() if callable(fn) else None
    except Exception:  # noqa: BLE001 - unreadable settings: use the defaults
        return None


def _last_run_meta(request: Request) -> dict[str, Any] | None:
    jobs = getattr(request.app.state, "jobs", None)
    ids = getattr(jobs, "finished_ids", None)
    if not callable(ids):
        return None
    for sid in ids():
        state = jobs.get(sid)
        meta = ((getattr(state, "result", None) or {}).get("run_meta")) if state else None
        if meta:
            return meta
    return None


def _hardware_view(hw: Hardware, config: dict[str, Any]) -> dict[str, Any]:
    copy = (config.get("compute") or {}).get("copy") or {}
    gpu_class = str((config.get("compute") or {}).get("gpu_class_label", ""))
    reasons = (config.get("compute") or {}).get("reasons") or {}
    vram_gb = round(hw.gpu_vram_mb / _MB_PER_GB) if hw.gpu_vram_mb else None
    return {
        **hw.as_dict(),
        "ram_gb": round(hw.ram_total_mb / _MB_PER_GB) if hw.ram_total_mb else None,
        "gpu_class": gpu_class if hw.gpu_present else None,
        "gpu_vram_gb": vram_gb,
        "build_label": copy.get("build_gpu" if hw.build == "gpu" else "build_cpu", ""),
        "gpu_reason_text": reasons.get(hw.gpu_reason or "", "") if not hw.gpu_usable else "",
    }


def build_view(request: Request, hw: Hardware | None = None) -> dict[str, Any]:
    config = load_config()[0]
    cfg = config.get("compute") or {}
    hw = hw or detect_hardware()
    settings = normalise(_saved(request), config, hw)
    plan = resolve(settings, hw, config)
    reasons = cfg.get("reasons") or {}
    last = _last_run_meta(request)

    any_gpu = any(slot_gpu_state(config, hw, s)[0] for s in slot_ids(config))
    gpu_why = str(reasons.get(hw.gpu_reason or "no_gpu", ""))
    modes = []
    for mid, m in (cfg.get("modes") or {}).items():
        needs_gpu = mid in ("pure_gpu", "mixed", "custom")
        enabled = any_gpu or not needs_gpu
        modes.append(
            {
                "id": mid,
                "label": m.get("label", mid),
                "description": m.get("description", ""),
                "enabled": enabled,
                "reason": "" if enabled else gpu_why,
                "selectable": mid != "custom",
            }
        )
    slots = []
    for sid in slot_ids(config):
        s = cfg["slots"][sid]
        ok, why = slot_gpu_state(config, hw, sid)
        reason = ""
        if why == "not_installed":
            reason = str(s.get("not_installed_reason") or reasons.get("not_installed", ""))
        elif why == "unsupported_slot":
            reason = str(s.get("gpu_reason") or reasons.get("unsupported_slot", ""))
        elif why:
            reason = str(reasons.get(why, ""))
        slots.append(
            {
                "id": sid,
                "label": s.get("label", sid),
                "detail": s.get("detail", ""),
                "installed": bool(s.get("installed", True)),
                "gpu_enabled": ok,
                "gpu_reason": reason,
                "choice": settings.slots.get(sid, "auto"),
                "effective_device": plan.slots[sid].device,
                "last_run": slot_last_run(config, sid, last),
            }
        )
    return {
        "settings": settings.as_dict(),
        "hardware": _hardware_view(hw, config),
        "modes": modes,
        "slots": slots,
        "devices": [
            {"id": k, "label": v} for k, v in (cfg.get("device_labels") or {}).items()
        ],
        "limits": {
            "cpu_threads": {"min": 0, "max": hw.cpu_threads},
            "vram_headroom_mb": dict((cfg.get("limits") or {}).get("vram_headroom_mb") or {}),
            "vram_enabled": hw.gpu_usable,
        },
        "hint": recommend_hint(last, hw, config),
        "copy": dict(cfg.get("copy") or {}),
        "default_mode": default_settings(config).mode,
    }


@router.get("/compute")
def get_compute(request: Request) -> dict[str, Any]:
    return build_view(request)


@router.put("/compute")
def put_compute(request: Request, body: ComputeIn) -> dict[str, Any]:
    config = load_config()[0]
    hw = detect_hardware()
    settings = normalise(body.model_dump(), config, hw)
    save = getattr(_store(request), "save_compute", None)
    if callable(save):
        save(settings.as_dict())
    return build_view(request, hw)


@router.post("/compute/reset")
def reset_compute(request: Request) -> dict[str, Any]:
    """Back to Recommended with the default limits. The sampling switch is left as it was."""
    config = load_config()[0]
    fresh = default_settings(config)
    fresh.sampling = normalise(_saved(request), config).sampling
    save = getattr(_store(request), "save_compute", None)
    if callable(save):
        save(fresh.as_dict())
    return build_view(request)
