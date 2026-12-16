"""Manifest ↔ generated-table parity and world-language integrity tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from zavox.languages_data import (
    ENGLISH_NAMES,
    LANGUAGE_TIERS,
    NATIVE_NAMES,
    RTL_LANGUAGES,
    SHORT_LABELS,
    SUPPORTED_LANGUAGES,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "languages.json"
JS_PATH = REPO_ROOT / "extension" / "zavox@ibadat-ali86.github.io" / "languages_gen.js"

# RTL script languages within the Whisper set.
REQUIRED_RTL_CODES = {"ar", "fa", "he", "ps", "sd", "ur", "yi"}


def _manifest_entries() -> list[dict[str, Any]]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = manifest["languages"]
    return entries


def _js_entries() -> list[dict[str, Any]]:
    source = JS_PATH.read_text(encoding="utf-8")
    start = source.index("[")
    end = source.rindex("]")
    body = source[start + 1 : end].strip().rstrip(",")
    entries: list[dict[str, Any]] = json.loads(f"[{body}]")
    return entries


def test_manifest_ids_match_generated_python_table() -> None:
    ids = [str(entry["id"]) for entry in _manifest_entries()]
    assert tuple(ids) == SUPPORTED_LANGUAGES


def test_manifest_matches_generated_js_table() -> None:
    assert _js_entries() == _manifest_entries()


def test_generated_metadata_tables_are_consistent() -> None:
    for entry in _manifest_entries():
        code = str(entry["id"])
        assert ENGLISH_NAMES[code] == entry["english"]
        assert NATIVE_NAMES[code] == entry["native"]
        assert SHORT_LABELS[code] == entry["short"]
        assert LANGUAGE_TIERS[code] == entry["tier"]
        assert (code in RTL_LANGUAGES) == bool(entry["rtl"])


def test_rtl_language_set() -> None:
    assert set(RTL_LANGUAGES) == REQUIRED_RTL_CODES


def test_world_coverage_and_tier_bounds() -> None:
    # Every language the Whisper tokenizer defines (99 original + yue).
    assert len(SUPPORTED_LANGUAGES) == 100
    assert LANGUAGE_TIERS["en"] == 1
    for essential in ("bn", "es", "zh", "ar", "sw", "yo", "su", "ha", "is", "yi"):
        assert essential in SUPPORTED_LANGUAGES
    assert set(LANGUAGE_TIERS.values()) <= {1, 2, 3}
