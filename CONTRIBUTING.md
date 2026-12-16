# Contributing to Zavox

Contributions, bug reports, and pull requests are welcome. See
[ROADMAP.md](ROADMAP.md) for the current direction and good-first-issue ideas.

## Development Setup

```bash
git clone https://github.com/Ibadat-Ali86/zavox.git
cd zavox
uv sync --group dev
```

## Quality Checks

Run all checks locally before opening a pull request:

```bash
uv run pytest -v
uv run ruff check daemon tests scripts
uv run mypy daemon/src
uv run python scripts/gen_languages.py --check
glib-compile-schemas --strict extension/zavox@ibadat-ali86.github.io/schemas/
node --check \
  extension/zavox@ibadat-ali86.github.io/constants.js \
  extension/zavox@ibadat-ali86.github.io/extension.js \
  extension/zavox@ibadat-ali86.github.io/prefs.js
```

## Adding a Language

All 100 Whisper languages already ship in [`languages.json`](languages.json).
To adjust a language's metadata (tier, native name, RTL flag), edit the manifest
and run `uv run python scripts/gen_languages.py` — the daemon and extension
tables regenerate automatically. Open a PR with the manifest diff plus the
regenerated files; the CI parity check enforces they stay in sync. To extend the
hallucination phrase list with echoes you observe in your language, add the
normalized phrase to `HALLUCINATION_PHRASES` in
`daemon/src/zavox/transcriber.py` with a test fixture.

## Project Layout

- `daemon/src/zavox/` — Python 3.12 `systemd --user` daemon (`evdev`, `parecord`, `faster-whisper`, `dbus-fast`)
- `extension/zavox@ibadat-ali86.github.io/` — GNOME Shell 46–50 ESM extension, Adwaita preferences, GSettings schema, and styling
- `languages.json` — canonical world-language manifest (single source of truth)
- `systemd/` — User systemd unit file
- `scripts/` — Idempotent install/uninstall scripts and the language-table generator
- `tests/` — Unit and session D-Bus contract tests
