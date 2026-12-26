"""Unit tests for configuration validation, corrections, and atomic persistence."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from zavox.config import (
    ConfigError,
    DaemonConfig,
    apply_corrections,
    load_config,
    load_corrections,
    save_config,
    save_corrections,
    validate_config,
    validate_corrections,
    validate_vocabulary,
)


def test_validate_config_defaults() -> None:
    cfg = validate_config({})
    assert cfg.model_size == "small"
    assert cfg.hotkey == "KEY_RIGHTALT"
    assert cfg.language == "auto"
    assert cfg.task == "translate"
    assert cfg.activation_mode == "hold"
    assert cfg.device == "cpu"
    assert cfg.compute_type == "int8"
    assert cfg.max_recording_seconds == 120.0
    assert cfg.custom_vocabulary == ()
    assert cfg.cpu_threads == 0  # 0 = auto-detect
    assert cfg.noise_filter is True
    assert cfg.vad_min_silence_ms == 300


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("model_size", "large-v3-malicious"),
        ("hotkey", "KEY_A; rm -rf /"),
        ("language", "xx"),
        ("task", "summarize"),
        ("activation_mode", "double_tap"),
        ("device", "tpu"),
        ("compute_type", "bfloat16"),
        ("cpu_threads", 17),
        ("cpu_threads", 99),
        ("cpu_threads", True),
        ("max_recording_seconds", 1.0),
        ("max_recording_seconds", 9999.0),
        ("min_recording_seconds", 0.0),
        ("noise_filter", "yes"),
        ("noise_filter", 1),
        ("vad_min_silence_ms", 50),
        ("vad_min_silence_ms", 5000),
        ("vad_min_silence_ms", True),
    ],
)
def test_validate_config_rejects_invalid_values(field: str, bad_value: object) -> None:
    with pytest.raises(ConfigError):
        validate_config({field: bad_value})


@pytest.mark.parametrize(
    "lang",
    [
        "auto",
        # Original South-Asian set
        "en", "ur", "hi", "pa", "ps", "sd", "ar",
        # Tier-1 world languages
        "bn", "es", "fr", "de", "pt", "ru", "zh", "yue", "ja", "ko", "sw", "tl",
        # Tier-2 / Tier-3 long tail
        "yo", "su", "ha", "is", "yi",
    ],
)
def test_validate_config_accepts_world_languages(lang: str) -> None:
    cfg = validate_config({"language": lang})
    assert cfg.language == lang


def test_validate_config_accepts_auto_cpu_threads_and_noise_settings() -> None:
    cfg = validate_config({"cpu_threads": 0, "noise_filter": False, "vad_min_silence_ms": 800})
    assert cfg.cpu_threads == 0
    assert cfg.noise_filter is False
    assert cfg.vad_min_silence_ms == 800


def test_validate_vocabulary_and_corrections_bounds() -> None:
    assert validate_vocabulary(["Zavox", " FastAPI "]) == ("Zavox", "FastAPI")
    with pytest.raises(ConfigError):
        validate_vocabulary(["x"] * 51)
    with pytest.raises(ConfigError):
        validate_vocabulary([""])

    assert validate_corrections({"zavoks": "Zavox"}) == {"zavoks": "Zavox"}
    with pytest.raises(ConfigError):
        validate_corrections(["not", "a", "dict"])
    with pytest.raises(ConfigError):
        validate_corrections({"": "x"})


def test_apply_corrections_whole_word_and_longest_first() -> None:
    corrections = {
        "zavoks": "Zavox",
        "fast api": "FastAPI",
        "api": "API",
    }
    text = "Run zavoks with fast api and rest api."
    assert apply_corrections(text, corrections) == "Run Zavox with FastAPI and rest API."


def test_save_and_load_config_and_corrections_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    corr_path = tmp_path / "corrections.json"
    cfg = DaemonConfig(
        model_size="small",
        hotkey="KEY_F9",
        language="pa",
        task="translate",
        activation_mode="toggle",
        device="cuda",
        compute_type="float16",
        cpu_threads=2,
        max_recording_seconds=300.0,
        custom_vocabulary=("Zavox", "CTranslate2"),
        noise_filter=False,
        vad_min_silence_ms=500,
    )
    save_config(cfg, cfg_path)
    loaded = load_config(cfg_path)
    assert loaded == cfg
    if sys.platform != "win32":
        assert (cfg_path.stat().st_mode & 0o777) == 0o600

    save_corrections({"zavoks": "Zavox"}, corr_path)
    assert load_corrections(corr_path) == {"zavoks": "Zavox"}
    if sys.platform != "win32":
        assert (corr_path.stat().st_mode & 0o777) == 0o600


def test_load_config_missing_returns_defaults(tmp_path: Path) -> None:
    assert load_config(tmp_path / "does-not-exist.json") == DaemonConfig()
    assert load_corrections(tmp_path / "no-corrections.json") == {}


def test_load_config_corrupt_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)
