# Contributing to Zavox

Contributions, bug reports, and pull requests are welcome.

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
uv run ruff check daemon tests
uv run mypy daemon/src
glib-compile-schemas --strict extension/zavox@ibadat-ali86.github.io/schemas/
node --check \
  extension/zavox@ibadat-ali86.github.io/constants.js \
  extension/zavox@ibadat-ali86.github.io/extension.js \
  extension/zavox@ibadat-ali86.github.io/prefs.js
```

## Project Layout

- `daemon/src/zavox/` — Python 3.12 `systemd --user` daemon (`evdev`, `parecord`, `faster-whisper`, `dbus-fast`)
- `extension/zavox@ibadat-ali86.github.io/` — GNOME Shell 46/47/48 ESM extension, Adwaita preferences, GSettings schema, and styling
- `systemd/` — User systemd unit file
- `scripts/` — Idempotent install and uninstall scripts
- `tests/` — Unit and session D-Bus contract tests
