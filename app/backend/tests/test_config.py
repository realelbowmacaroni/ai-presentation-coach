import re

import pytest
import yaml

from coach.config import DEFAULT_PATH, ConfigError, load_config


def _write(tmp_path, cfg):
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return p


def test_default_config_loads():
    cfg, h = load_config()
    assert h.startswith("sha256:")
    assert cfg["fillers"]["engine"]
    assert set(cfg["presets"]) == {"Class", "Pitch", "Lab-Research", "Other"}


def test_config_hash_stable(tmp_path):
    cfg, h1 = load_config()
    _, h2 = load_config()
    assert h1 == h2
    changed = {**cfg, "S2": {**cfg["S2"], "min_pause_s": 0.3}}
    _, h3 = load_config(_write(tmp_path, changed))
    assert h3 != h1


def test_missing_key_raises(tmp_path):
    cfg, _ = load_config()
    del cfg["caveats"]
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, cfg))


def test_missing_preset_raises(tmp_path):
    cfg, _ = load_config()
    del cfg["presets"]["Pitch"]
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, cfg))


def test_no_prompted_whisper_fallback():
    cfg, _ = load_config()
    assert "fallback" not in cfg["fillers"]
    assert "fallback" not in cfg["caveats"]
    text = DEFAULT_PATH.read_text(encoding="utf-8").lower()
    assert "prompted-whisper" not in text
    assert "whisper" not in cfg["fillers"]["engine"].lower().replace("crisperwhisper", "")


def test_no_banned_wording():
    cfg, _ = load_config()
    for text in cfg["caveats"].values():
        assert not re.search(r"\b(good|bad|poor)\b", text, re.IGNORECASE)
        assert not re.search(r"\baim for\b", text, re.IGNORECASE)
