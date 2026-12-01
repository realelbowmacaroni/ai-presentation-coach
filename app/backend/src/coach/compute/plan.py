"""Compute settings (OPT-1): validation, presets and the per-slot device plan.

Mode presets, labels and limits come from ``compute`` in thresholds.yaml (D5). This module
only applies them. A GPU choice that cannot be honoured resolves to the CPU for that slot with
a reason key; it never raises.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from coach.compute.hardware import Hardware

DEVICES = ("auto", "gpu", "cpu")
CPU_ONLY_MODES = ("pure_cpu",)


def _cfg(config: dict[str, Any]) -> dict[str, Any]:
    return config.get("compute") or {}


def slot_ids(config: dict[str, Any]) -> list[str]:
    return list((_cfg(config).get("slots") or {}).keys())


@dataclass
class ComputeSettings:
    mode: str
    slots: dict[str, str]
    cpu_threads: int = 0
    vram_headroom_mb: int = 0
    sampling: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "slots": dict(self.slots),
            "cpu_threads": self.cpu_threads,
            "vram_headroom_mb": self.vram_headroom_mb,
            "sampling": self.sampling,
        }


def preset_slots(config: dict[str, Any], mode: str) -> dict[str, str]:
    preset = ((_cfg(config).get("modes") or {}).get(mode) or {}).get("slots") or {}
    return {s: str(preset.get(s, "auto")) for s in slot_ids(config)}


def default_settings(config: dict[str, Any]) -> ComputeSettings:
    d = _cfg(config).get("defaults") or {}
    mode = str(d.get("mode", "recommended"))
    return ComputeSettings(
        mode=mode,
        slots=preset_slots(config, mode),
        cpu_threads=int(d.get("cpu_threads", 0)),
        vram_headroom_mb=int(d.get("vram_headroom_mb", 0)),
        sampling=bool(d.get("sampling", True)),
    )


def _int_in(value: Any, low: int, high: int | None, fallback: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return fallback
    n = int(value)
    n = max(n, low)
    return min(n, high) if high is not None else n


def normalise(raw: Any, config: dict[str, Any], hw: Hardware | None = None) -> ComputeSettings:
    """Coerce stored or posted settings into a valid ``ComputeSettings``.

    Unknown modes or devices fall back to the defaults; numbers are clamped to the limits in
    config. A per-slot change on top of ``mixed`` becomes ``custom``; a fixed preset always
    wins over any per-slot values sent with it.
    """
    base = default_settings(config)
    if not isinstance(raw, dict):
        return base
    cfg = _cfg(config)
    modes = cfg.get("modes") or {}
    mode = raw.get("mode")
    if mode not in modes:
        mode = base.mode
    limits = (cfg.get("limits") or {}).get("vram_headroom_mb") or {}
    max_threads = hw.cpu_threads if hw is not None else None
    threads = _int_in(raw.get("cpu_threads"), 0, max_threads, base.cpu_threads)
    vram = _int_in(
        raw.get("vram_headroom_mb"),
        int(limits.get("min", 0)),
        int(limits["max"]) if "max" in limits else None,
        base.vram_headroom_mb,
    )
    sampling = raw.get("sampling")
    sampling = base.sampling if not isinstance(sampling, bool) else sampling
    if mode in ("mixed", "custom"):
        sent = raw.get("slots") if isinstance(raw.get("slots"), dict) else {}
        fallback = preset_slots(config, "mixed")
        slots = {
            s: (sent[s] if sent.get(s) in DEVICES else fallback[s]) for s in slot_ids(config)
        }
        if mode == "mixed" and slots != fallback:
            mode = "custom"
    else:
        slots = preset_slots(config, mode)
    return ComputeSettings(mode, slots, threads, vram, sampling)


@dataclass
class SlotPlan:
    slot: str
    requested: str  # auto | gpu | cpu
    device: str | None  # cpu | gpu | None when the model is not part of this version
    fallback: str | None = None  # reason key in compute.fallback_reasons / reasons
    notice: bool = False  # True when the user asked for the GPU and gets the CPU


@dataclass
class ComputePlan:
    settings: ComputeSettings
    slots: dict[str, SlotPlan] = field(default_factory=dict)

    def device(self, slot: str) -> str:
        p = self.slots.get(slot)
        return (p.device if p is not None else None) or "cpu"

    @property
    def cpu_threads(self) -> int:
        return self.settings.cpu_threads

    @property
    def vram_headroom_mb(self) -> int:
        return self.settings.vram_headroom_mb


def slot_gpu_state(config: dict[str, Any], hw: Hardware, slot: str) -> tuple[bool, str | None]:
    """(GPU choosable for this slot on this computer, plain-reason key when it is not)."""
    s = (_cfg(config).get("slots") or {}).get(slot) or {}
    if not s.get("installed", True):
        return False, "not_installed"
    if not s.get("gpu_capable", False):
        return False, "unsupported_slot"
    if not hw.gpu_usable:
        return False, hw.gpu_reason or "no_gpu"
    return True, None


def resolve(settings: ComputeSettings, hw: Hardware, config: dict[str, Any]) -> ComputePlan:
    plan = ComputePlan(settings=settings)
    for slot in slot_ids(config):
        requested = settings.slots.get(slot, "auto")
        ok, why = slot_gpu_state(config, hw, slot)
        if why == "not_installed":
            plan.slots[slot] = SlotPlan(slot, requested, None, why)
        elif requested == "gpu" and not ok:
            # Pure GPU on a slot that simply has no GPU path is expected, not a surprise.
            plan.slots[slot] = SlotPlan(
                slot, requested, "cpu", why, notice=why != "unsupported_slot"
            )
        elif requested == "cpu" or not ok:
            plan.slots[slot] = SlotPlan(slot, requested, "cpu")
        else:
            plan.slots[slot] = SlotPlan(slot, requested, "gpu")
    return plan


def slot_label(config: dict[str, Any], slot: str) -> str:
    return str(((_cfg(config).get("slots") or {}).get(slot) or {}).get("label", slot))


def fallback_text(config: dict[str, Any], slot: str, reason: str, key: str = "fallback_notice") -> str:
    reasons = _cfg(config).get("fallback_reasons") or {}
    plain = str(reasons.get(reason) or reasons.get("gpu_error", ""))
    return str(_cfg(config).get(key, "")).format(slot=slot_label(config, slot), reason=plain)


def slot_last_run(config: dict[str, Any], slot: str, run_meta: dict[str, Any] | None) -> dict[str, Any] | None:
    """Time and memory a slot used in the given run, from its ``run_meta`` (None if unknown)."""
    if not run_meta:
        return None
    wanted = set(((_cfg(config).get("slots") or {}).get(slot) or {}).get("stages") or [])
    rows = [s for s in run_meta.get("stages") or [] if s.get("stage") in wanted]
    if not rows:
        return None
    seconds = round(sum(float(r.get("seconds") or 0) for r in rows), 2)

    def peak(key: str) -> float | None:
        vals = [
            ((r.get("hardware") or {}).get(key) or {}).get("peak")
            for r in rows
            if (r.get("hardware") or {}).get(key)
        ]
        return max(vals) if vals else None

    used = (run_meta.get("devices") or {}).get(slot) or {}
    return {
        "seconds": seconds,
        "ram_mb": peak("ram_mb"),
        "vram_mb": peak("vram_mb"),
        "device": used.get("device"),
    }


def recommend_hint(
    run_meta: dict[str, Any] | None, hw: Hardware, config: dict[str, Any]
) -> str | None:
    """A suggestion (never applied) when one model that could use the GPU dominated a CPU run."""
    if not run_meta or not hw.gpu_usable:
        return None
    cfg = _cfg(config)
    total = float(run_meta.get("total_seconds") or 0)
    if total < float(cfg.get("recommend_min_s", 0)) or total <= 0:
        return None
    best: tuple[float, str] | None = None
    for slot in slot_ids(config):
        ok, _ = slot_gpu_state(config, hw, slot)
        info = slot_last_run(config, slot, run_meta)
        if not ok or info is None or info.get("device") != "cpu":
            continue
        share = float(info["seconds"]) / total
        if share >= float(cfg.get("recommend_share", 1)) and (best is None or share > best[0]):
            best = (share, slot)
    if best is None:
        return None
    copy = cfg.get("copy") or {}
    return str(copy.get("hint_gpu", "")).format(
        slot=slot_label(config, best[1]), percent=round(best[0] * 100)
    )
