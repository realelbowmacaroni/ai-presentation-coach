"""Load and validate app/config/thresholds.yaml and compute its config_hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "config" / "thresholds.yaml"

REQUIRED_KEYS = (
    "pipeline_version",
    "asr",
    "fillers",
    "framing_gate",
    "S1",
    "S2",
    "S4",
    "B1",
    "D2",
    "llm",
    "storage",
    "presets",
    "caveats",
    "copy",
)
REQUIRED_PRESETS = ("Class", "Pitch", "Lab-Research", "Other")


class ConfigError(ValueError):
    """Raised when the config is missing a required key or is malformed."""


def validate(cfg: Any) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        raise ConfigError("config root must be a mapping")
    for key in REQUIRED_KEYS:
        if key not in cfg:
            raise ConfigError(f"missing required config key: {key}")
    for preset in REQUIRED_PRESETS:
        if preset not in (cfg["presets"] or {}):
            raise ConfigError(f"missing required preset: {preset}")
    if not (cfg["fillers"] or {}).get("engine"):
        raise ConfigError("missing required config key: fillers.engine")
    return cfg


def compute_hash(cfg: dict[str, Any]) -> str:
    """SHA-256 of the canonical-JSON form of the parsed config."""
    canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_config(path: str | Path | None = None) -> tuple[dict[str, Any], str]:
    """Return (config dict, config_hash). Fails loudly on a missing required key."""
    p = Path(path) if path is not None else DEFAULT_PATH
    cfg = validate(yaml.safe_load(p.read_text(encoding="utf-8")))
    return cfg, compute_hash(cfg)
