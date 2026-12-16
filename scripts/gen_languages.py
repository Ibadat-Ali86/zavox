#!/usr/bin/env python3
"""Generate the Python and GJS language tables from the canonical languages.json.

Single source of truth: ``languages.json`` at the repository root.

Usage:
    uv run python scripts/gen_languages.py            # regenerate both tables
    uv run python scripts/gen_languages.py --check    # CI drift check, exits 1 on diff
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "languages.json"
PYTHON_OUT = REPO_ROOT / "daemon" / "src" / "zavox" / "languages_data.py"
JS_OUT = REPO_ROOT / "extension" / "zavox@ibadat-ali86.github.io" / "languages_gen.js"

# Ground truth: the exact language codes defined by the OpenAI Whisper
# tokenizer (whisper/tokenizer.py): the original 99 plus "yue" (Cantonese,
# added with large-v3) = 100. The manifest must cover this set precisely.
WHISPER_LANGUAGE_CODES: frozenset[str] = frozenset(
    {
        "en", "zh", "de", "es", "ru", "ko", "fr", "ja", "pt", "tr",
        "pl", "ca", "nl", "ar", "sv", "it", "id", "hi", "fi", "vi",
        "he", "uk", "el", "ms", "cs", "ro", "da", "hu", "ta", "no",
        "th", "ur", "hr", "bg", "lt", "la", "mi", "ml", "cy", "sk",
        "te", "fa", "lv", "bn", "sr", "az", "sl", "kn", "et", "mk",
        "br", "eu", "is", "hy", "ne", "mn", "bs", "kk", "sq", "sw",
        "gl", "mr", "pa", "si", "km", "sn", "yo", "so", "af", "oc",
        "ka", "be", "tg", "sd", "gu", "am", "yi", "lo", "uz", "fo",
        "ht", "ps", "tk", "nn", "mt", "sa", "lb", "my", "bo", "tl",
        "mg", "as", "tt", "haw", "ln", "ha", "ba", "jw", "su", "yue",
    }
)

VALID_TIERS: frozenset[int] = frozenset({1, 2, 3})


def load_manifest() -> list[dict[str, Any]]:
    """Load and validate the canonical language manifest."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    languages = manifest.get("languages")
    if not isinstance(languages, list):
        raise ValueError("languages.json must contain a 'languages' array")

    seen: set[str] = set()
    for entry in languages:
        required = ("id", "english", "native", "short", "rtl", "tier")
        missing = [key for key in required if key not in entry]
        if missing:
            raise ValueError(f"language entry missing keys {missing}: {entry}")
        code = entry["id"]
        if not isinstance(code, str) or not code.islower() or not code.isalpha():
            raise ValueError(f"invalid language id: {code!r}")
        if code in seen:
            raise ValueError(f"duplicate language id: {code!r}")
        if not all(isinstance(entry[k], str) and entry[k].strip() for k in
                   ("english", "native", "short")):
            raise ValueError(f"empty text field for language {code!r}")
        if not isinstance(entry["rtl"], bool):
            raise ValueError(f"rtl must be boolean for language {code!r}")
        if entry["tier"] not in VALID_TIERS:
            raise ValueError(f"tier must be in {sorted(VALID_TIERS)} for {code!r}")
        seen.add(code)

    extra = seen - WHISPER_LANGUAGE_CODES
    absent = WHISPER_LANGUAGE_CODES - seen
    if extra:
        raise ValueError(f"manifest codes not in Whisper tokenizer: {sorted(extra)}")
    if absent:
        raise ValueError(f"Whisper languages missing from manifest: {sorted(absent)}")

    ordered = sorted(languages, key=lambda e: (e["tier"], e["english"]))
    if ordered != languages:
        raise ValueError("manifest array must be sorted by (tier, english)")
    return languages


def render_python(languages: list[dict[str, Any]]) -> str:
    """Render daemon/src/zavox/languages_data.py."""
    code_items = [f'"{e["id"]}"' for e in languages]
    wrapped_codes = ",\n    ".join(
        ", ".join(code_items[i : i + 8]) for i in range(0, len(code_items), 8)
    )
    codes = f"\n    {wrapped_codes},\n"
    english = "".join(f'    "{e["id"]}": "{e["english"]}",\n' for e in languages)
    native = "".join(
        f'    "{e["id"]}": "{e["native"]}",\n' for e in languages
    )
    shorts = "".join(f'    "{e["id"]}": "{e["short"]}",\n' for e in languages)
    rtl = ", ".join(f'"{e["id"]}"' for e in languages if e["rtl"])
    tiers = "".join(f'    "{e["id"]}": {e["tier"]},\n' for e in languages)

    return f'''"""AUTO-GENERATED from languages.json by scripts/gen_languages.py — do not edit.

Canonical world-language table for the Zavox daemon ({len(languages)} Whisper languages).
"""

from __future__ import annotations

SUPPORTED_LANGUAGES: tuple[str, ...] = ({codes})

ENGLISH_NAMES: dict[str, str] = {{
{english}}}

NATIVE_NAMES: dict[str, str] = {{
{native}}}

SHORT_LABELS: dict[str, str] = {{
{shorts}}}

RTL_LANGUAGES: frozenset[str] = frozenset({{{rtl}}})

LANGUAGE_TIERS: dict[str, int] = {{
{tiers}}}

LANGUAGE_COUNT: int = {len(languages)}
'''


def render_js(languages: list[dict[str, Any]]) -> str:
    """Render extension languages_gen.js."""
    entries = ",\n".join(
        "  " + json.dumps(
            {
                "id": e["id"],
                "english": e["english"],
                "native": e["native"],
                "short": e["short"],
                "rtl": e["rtl"],
                "tier": e["tier"],
            },
            ensure_ascii=False,
        )
        for e in languages
    )
    return f"""// AUTO-GENERATED from languages.json by scripts/gen_languages.py — do not edit.
//
// Canonical world-language table for the GNOME Shell extension
// ({len(languages)} Whisper languages, sorted by tier then English name).

export const LANGUAGE_META = [
{entries},
];
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify generated files match the manifest instead of rewriting them",
    )
    args = parser.parse_args()

    try:
        languages = load_manifest()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rendered = {
        PYTHON_OUT: render_python(languages),
        JS_OUT: render_js(languages),
    }

    had_drift = False
    for path, content in rendered.items():
        if args.check:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != content:
                print(
                    f"error: {path.relative_to(REPO_ROOT)} is out of date with "
                    "languages.json — run scripts/gen_languages.py",
                    file=sys.stderr,
                )
                had_drift = True
        else:
            path.write_text(content, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO_ROOT)} ({len(languages)} languages)")

    if had_drift:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
