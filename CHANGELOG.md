# Changelog

## Unreleased

- **Background Chunked Streaming**: `AudioRecorder` (`on_chunk`) and `ZavoxController` now flush `10s–20s` speech chunks on natural silence pauses and transcribe them in the background while you are still speaking, passing `context_prefix` across chunks.
- **CPU Latency Tuning**: Set `small` as default CPU model with `TRANSLATE_BEAM_SIZE = 2` and `multilingual=False`, cutting 80s voiceover post-release wait to ~4.7s on CPU.
- **CI**: Run `pytest` under `dbus-run-session` in `.github/workflows/ci.yml` so D-Bus contract tests pass on headless GitHub Actions runners.

## v0.1.0 (2026-12-07)

- **Rebrand**: Renamed from `whisper-ptt` to **Zavox** (`zavox` Python package, `zavox@ibadat-ali86.github.io` GNOME extension, `com.github.ibadatali86.Zavox` D-Bus service, `~/.config/zavox/`). *(Note: configurations saved under `~/.config/whisper-ptt/config.json` do not migrate automatically.)*
- **GNOME Compatibility**: Widened `shell-version` to `["46", "47", "48"]`.
- **Languages & Translation**: Added Punjabi (`pa`), Pashto (`ps`), Sindhi (`sd`), and Arabic (`ar`) alongside `auto`, `ur`, `hi`, and `en`; raised translate `beam_size` to `5`, added Hinglish + coding `initial_prompt`, set `medium` as default, and added opt-in `large-v3` / `large-v3-turbo`.
- **Controls**: Exposed `max-recording-seconds` (up to `300s`), `activation_mode` (`hold` or `toggle`), optional `device` (`cpu`/`cuda`) + `compute_type` with automatic CPU fallback, `custom_vocabulary`, and `~/.config/zavox/corrections.json` post-processing overrides.
- **Docs**: Added `SECURITY.md` and `Permissions & Privacy` documentation.
