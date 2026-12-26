"""Validated configuration, custom vocabulary, and word-corrections for Zavox."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from zavox.languages_data import SUPPORTED_LANGUAGES

DEFAULT_MODEL_SIZE = "small"
DEFAULT_HOTKEY = "KEY_RIGHTALT"
DEFAULT_LANGUAGE = "auto"
DEFAULT_TASK = "translate"
DEFAULT_ACTIVATION_MODE = "hold"
DEFAULT_DEVICE = "cpu"
DEFAULT_COMPUTE_TYPE = "int8"
DEFAULT_CPU_THREADS = 0  # 0 = auto-detect from physical CPU count
DEFAULT_MAX_RECORDING_SECONDS = 120.0
DEFAULT_MIN_RECORDING_SECONDS = 0.25
DEFAULT_NOISE_FILTER = True
DEFAULT_VAD_MIN_SILENCE_MS = 300

MIN_CPU_THREADS = 0  # 0 means auto-detect
MAX_CPU_THREADS = 16
MIN_RECORDING_CAP_SECONDS = 5.0
MAX_RECORDING_CAP_SECONDS = 300.0
MIN_VAD_MIN_SILENCE_MS = 100
MAX_VAD_MIN_SILENCE_MS = 2000
MAX_VOCAB_ENTRIES = 50
MAX_VOCAB_ITEM_LEN = 64
MAX_CORRECTION_ENTRIES = 200
MAX_CORRECTION_ITEM_LEN = 128

ALLOWED_MODELS: frozenset[str] = frozenset(
    {
        "tiny.en",
        "tiny",
        "base.en",
        "base",
        "small.en",
        "small",
        "medium.en",
        "medium",
        "large-v3",
        "large-v3-turbo",
    }
)

ALLOWED_HOTKEYS: frozenset[str] = frozenset(
    {
        "KEY_RIGHTALT",
        "KEY_RIGHTCTRL",
        "KEY_F8",
        "KEY_F9",
        "KEY_F10",
        "KEY_F12",
        "KEY_PAUSE",
        "KEY_SCROLLLOCK",
        "KEY_CAPSLOCK",
    }
)

ALLOWED_LANGUAGES: frozenset[str] = frozenset(SUPPORTED_LANGUAGES) | {"auto"}
ALLOWED_TASKS: frozenset[str] = frozenset({"transcribe", "translate"})
ALLOWED_ACTIVATION_MODES: frozenset[str] = frozenset({"hold", "toggle"})
ALLOWED_DEVICES: frozenset[str] = frozenset({"cpu", "cuda"})
ALLOWED_COMPUTE_TYPES: frozenset[str] = frozenset({"int8", "float16", "float32"})


class ConfigError(ValueError):
    """Raised when configuration values fail allowlist or range validation."""


@dataclass(frozen=True, slots=True)
class DaemonConfig:
    """Immutable validated daemon configuration."""

    model_size: str = DEFAULT_MODEL_SIZE
    hotkey: str = DEFAULT_HOTKEY
    language: str = DEFAULT_LANGUAGE
    task: str = DEFAULT_TASK
    activation_mode: str = DEFAULT_ACTIVATION_MODE
    device: str = DEFAULT_DEVICE
    compute_type: str = DEFAULT_COMPUTE_TYPE
    cpu_threads: int = DEFAULT_CPU_THREADS
    max_recording_seconds: float = DEFAULT_MAX_RECORDING_SECONDS
    min_recording_seconds: float = DEFAULT_MIN_RECORDING_SECONDS
    custom_vocabulary: tuple[str, ...] = ()
    noise_filter: bool = DEFAULT_NOISE_FILTER
    vad_min_silence_ms: int = DEFAULT_VAD_MIN_SILENCE_MS


def default_config_dir() -> Path:
    """Return the platform-appropriate user config directory for Zavox."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "zavox"
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "zavox"


def default_config_path() -> Path:
    """Return the XDG-compliant user config file path."""
    return default_config_dir() / "config.json"


def default_corrections_path() -> Path:
    """Return the XDG-compliant word corrections JSON file path."""
    return default_config_dir() / "corrections.json"


def validate_vocabulary(raw: object) -> tuple[str, ...]:
    """Validate custom_vocabulary list against size and length bounds."""
    if raw is None:
        return ()
    if not isinstance(raw, (list, tuple)):
        raise ConfigError("custom_vocabulary must be a list of strings")
    if len(raw) > MAX_VOCAB_ENTRIES:
        raise ConfigError(f"custom_vocabulary exceeds {MAX_VOCAB_ENTRIES} entries")

    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise ConfigError("custom_vocabulary entries must be strings")
        stripped = item.strip()
        if not stripped or len(stripped) > MAX_VOCAB_ITEM_LEN:
            raise ConfigError(
                f"custom_vocabulary entry must be 1..{MAX_VOCAB_ITEM_LEN} chars: {item!r}"
            )
        cleaned.append(stripped)
    return tuple(cleaned)


def validate_corrections(raw: object) -> dict[str, str]:
    """Validate misheard -> intended word-correction mapping."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError("corrections must be a JSON object mapping strings to strings")
    if len(raw) > MAX_CORRECTION_ENTRIES:
        raise ConfigError(f"corrections exceeds {MAX_CORRECTION_ENTRIES} entries")

    validated: dict[str, str] = {}
    for key, val in raw.items():
        if not isinstance(key, str) or not isinstance(val, str):
            raise ConfigError("corrections keys and values must be strings")
        src = key.strip()
        dst = val.strip()
        if not src or len(src) > MAX_CORRECTION_ITEM_LEN:
            raise ConfigError(f"Invalid correction key: {key!r}")
        if not dst or len(dst) > MAX_CORRECTION_ITEM_LEN:
            raise ConfigError(f"Invalid correction value: {val!r}")
        validated[src] = dst
    return validated


def apply_corrections(text: str, corrections: dict[str, str]) -> str:
    """Apply case-insensitive whole-word literal substitutions over transcribed text."""
    if not text or not corrections:
        return text

    # Sort longest phrases first so multi-word overrides win over single words.
    ordered_keys = sorted(corrections.keys(), key=len, reverse=True)
    lookup = {k.lower(): corrections[k] for k in ordered_keys}
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in ordered_keys) + r")\b",
        re.IGNORECASE,
    )
    return pattern.sub(lambda m: lookup[m.group(0).lower()], text)


def validate_config(raw: dict[str, Any]) -> DaemonConfig:
    """Validate untrusted dictionary fields against explicit allowlists and bounds."""
    model_size = raw.get("model_size", DEFAULT_MODEL_SIZE)
    if not isinstance(model_size, str) or model_size not in ALLOWED_MODELS:
        raise ConfigError(f"Unsupported model_size: {model_size!r}")

    hotkey = raw.get("hotkey", DEFAULT_HOTKEY)
    if not isinstance(hotkey, str) or hotkey not in ALLOWED_HOTKEYS:
        raise ConfigError(f"Unsupported hotkey: {hotkey!r}")

    language = raw.get("language", DEFAULT_LANGUAGE)
    if not isinstance(language, str) or language not in ALLOWED_LANGUAGES:
        raise ConfigError(f"Unsupported language: {language!r}")

    task = raw.get("task", DEFAULT_TASK)
    if not isinstance(task, str) or task not in ALLOWED_TASKS:
        raise ConfigError(f"Unsupported task: {task!r}")

    activation_mode = raw.get("activation_mode", DEFAULT_ACTIVATION_MODE)
    if not isinstance(activation_mode, str) or activation_mode not in ALLOWED_ACTIVATION_MODES:
        raise ConfigError(f"Unsupported activation_mode: {activation_mode!r}")

    device = raw.get("device", DEFAULT_DEVICE)
    if not isinstance(device, str) or device not in ALLOWED_DEVICES:
        raise ConfigError(f"Unsupported device: {device!r}")

    compute_type = raw.get("compute_type", DEFAULT_COMPUTE_TYPE)
    if not isinstance(compute_type, str) or compute_type not in ALLOWED_COMPUTE_TYPES:
        raise ConfigError(f"Unsupported compute_type: {compute_type!r}")

    cpu_threads = raw.get("cpu_threads", DEFAULT_CPU_THREADS)
    if (
        isinstance(cpu_threads, bool)
        or not isinstance(cpu_threads, int)
        or not (MIN_CPU_THREADS <= cpu_threads <= MAX_CPU_THREADS)
    ):
        raise ConfigError(f"Invalid cpu_threads: {cpu_threads!r}")

    noise_filter = raw.get("noise_filter", DEFAULT_NOISE_FILTER)
    if not isinstance(noise_filter, bool):
        raise ConfigError(f"Invalid noise_filter: {noise_filter!r}")

    vad_min_silence_ms = raw.get("vad_min_silence_ms", DEFAULT_VAD_MIN_SILENCE_MS)
    if (
        isinstance(vad_min_silence_ms, bool)
        or not isinstance(vad_min_silence_ms, int)
        or not (MIN_VAD_MIN_SILENCE_MS <= vad_min_silence_ms <= MAX_VAD_MIN_SILENCE_MS)
    ):
        raise ConfigError(f"Invalid vad_min_silence_ms: {vad_min_silence_ms!r}")

    max_sec = raw.get("max_recording_seconds", DEFAULT_MAX_RECORDING_SECONDS)
    if (
        isinstance(max_sec, bool)
        or not isinstance(max_sec, (int, float))
        or not (MIN_RECORDING_CAP_SECONDS <= float(max_sec) <= MAX_RECORDING_CAP_SECONDS)
    ):
        raise ConfigError(f"Invalid max_recording_seconds: {max_sec!r}")

    min_sec = raw.get("min_recording_seconds", DEFAULT_MIN_RECORDING_SECONDS)
    if (
        isinstance(min_sec, bool)
        or not isinstance(min_sec, (int, float))
        or not (0.05 <= float(min_sec) < float(max_sec))
    ):
        raise ConfigError(f"Invalid min_recording_seconds: {min_sec!r}")

    vocab = validate_vocabulary(raw.get("custom_vocabulary", ()))

    return DaemonConfig(
        model_size=model_size,
        hotkey=hotkey,
        language=language,
        task=task,
        activation_mode=activation_mode,
        device=device,
        compute_type=compute_type,
        cpu_threads=cpu_threads,
        max_recording_seconds=float(max_sec),
        min_recording_seconds=float(min_sec),
        custom_vocabulary=vocab,
        noise_filter=noise_filter,
        vad_min_silence_ms=vad_min_silence_ms,
    )


def _atomic_write_json(target: Path, payload_obj: object) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(payload_obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".zavox-", suffix=".tmp")
    try:
        os.chmod(tmp_name, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_config(path: Path | None = None) -> DaemonConfig:
    """Load and validate configuration from disk, returning defaults if absent."""
    target = path or default_config_path()
    if not target.exists():
        return DaemonConfig()

    try:
        raw_text = target.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to read config at {target}: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ConfigError(f"Config at {target} must be a JSON object")

    return validate_config(parsed)


def save_config(config: DaemonConfig, path: Path | None = None) -> None:
    """Atomically persist validated configuration with restrictive 0600 permissions."""
    target = path or default_config_path()
    data = asdict(config)
    data["custom_vocabulary"] = list(config.custom_vocabulary)
    _atomic_write_json(target, data)


def load_corrections(path: Path | None = None) -> dict[str, str]:
    """Load and validate word corrections from ~/.config/zavox/corrections.json."""
    target = path or default_corrections_path()
    if not target.exists():
        return {}

    try:
        parsed = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to read corrections at {target}: {exc}") from exc

    return validate_corrections(parsed)


def save_corrections(corrections: dict[str, str], path: Path | None = None) -> None:
    """Atomically persist validated word corrections with 0600 permissions."""
    target = path or default_corrections_path()
    _atomic_write_json(target, validate_corrections(corrections))
