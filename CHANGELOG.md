# Changelog

## v0.2.0 (Unreleased)

- **Windows 10/11 Support**: Added modular Windows backend under `daemon/src/zavox/windows/` (`sounddevice` adaptive chunking audio recorder, `pynput` hold/toggle global hotkey listener with AltGr alias, `pyperclip` + `Ctrl+V` auto-paste, and `pystray` system-tray app), platform-marked dependencies in `pyproject.toml`, zero-dependency `zavox.protocols`, `%APPDATA%\zavox` config path, `scripts/install.ps1` / `scripts/uninstall.ps1`, and a `windows-latest` CI job.
- **World Languages (100)**: Replaced the hardcoded 8-language allowlist with a canonical, tiered manifest (`languages.json`) covering every language the Whisper tokenizer defines (the original 99 plus Cantonese `yue`). The daemon allowlist (`languages_data.py`) and the GNOME extension picker (`languages_gen.js`) are generated from it by `scripts/gen_languages.py`, with a CI drift check. Native names, RTL flags, and per-language prompt biasing included.
- **Noise Robustness**: New FFT high-pass rumble filter (default on, `noise_filter`) removes sub-80 Hz energy before inference; adaptive noise-floor silence detection replaces the fixed RMS threshold for chunk flushing; `vad-min-silence-ms` (100–2000 ms) is now user-tunable via Preferences and D-Bus; exact-match Whisper-echo hallucination blocklist filters spurious segments ("Thanks for watching!", "Подписывайтесь на канал", …).
- **Live Partial Transcripts**: New `PartialTranscript` D-Bus signal; completed speech chunks appear in the GNOME OSD pill while you are still speaking.
- **Partial-on-Error Delivery**: A chunk transcription failure no longer discards the whole dictation — chunks transcribed before the failure are delivered, with a `partial_transcription` error notice.
- **Chunking Bug Fix**: The force-flush comparison compared buffer *bytes* against `MAX_CHUNK_SECONDS`, so every chunk was flushed at exactly 10 s; it now compares against `MAX_CHUNK_BYTES` and waits up to 20 s for a natural pause.
- **Auto CPU Threads**: `cpu_threads = 0` (new default) auto-detects from the CPU affinity mask.
- **Per-language Prompting**: Dictation with a specific language now injects "Spoken language: <Language>" into `initial_prompt` instead of always applying the Hinglish/English prompt.
- **Security**: Deep security scan (Mimosa, sealed `scan-…c7132c2a96a1`) reported 0 code findings across 24 reviewed files; full dependency set (36 packages) verified clean against OSV. One dev-only advisory found and remediated: upgraded `pytest` to `>=9.0.3` (CVE-2025-71176, local tmpdir DoS/symlink issue — dev tooling only, never shipped in the PyPI artifact) together with `pytest-asyncio>=1.0.0`, and pinned `asyncio_default_fixture_loop_scope` explicitly.
- **Packaging**: `requires-python` relaxed to `>=3.12` (3.13+ no longer blocked); GNOME `shell-version` extended to 46–50; extension metadata version 2; STATUS.md cleaned of local paths and token-based publish instructions (PyPI publishing uses Trusted Publishing OIDC).
- **Background Chunked Streaming**: `AudioRecorder` (`on_chunk`) and `ZavoxController` flush `10s–20s` speech chunks on natural silence pauses and transcribe them in the background while you are still speaking, passing `context_prefix` across chunks.
- **CPU Latency Tuning**: Set `small` as default CPU model with `TRANSLATE_BEAM_SIZE = 2` and `multilingual=False`, cutting 80s voiceover post-release wait to ~4.7s on CPU.
- **CI**: Run `pytest` under `dbus-run-session` in `.github/workflows/ci.yml` so D-Bus contract tests pass on headless GitHub Actions runners; added generated-language-table parity check and `scripts/` to Ruff.

## v0.1.0 (2026-12-07)

- **Rebrand**: Renamed from `whisper-ptt` to **Zavox** (`zavox` Python package, `zavox@ibadat-ali86.github.io` GNOME extension, `com.github.ibadatali86.Zavox` D-Bus service, `~/.config/zavox/`). *(Note: configurations saved under `~/.config/whisper-ptt/config.json` do not migrate automatically.)*
- **GNOME Compatibility**: Widened `shell-version` to `["46", "47", "48"]`.
- **Languages & Translation**: Added Punjabi (`pa`), Pashto (`ps`), Sindhi (`sd`), and Arabic (`ar`) alongside `auto`, `ur`, `hi`, and `en`; raised translate `beam_size` to `5`, added Hinglish + coding `initial_prompt`, set `medium` as default, and added opt-in `large-v3` / `large-v3-turbo`.
- **Controls**: Exposed `max-recording-seconds` (up to `300s`), `activation_mode` (`hold` or `toggle`), optional `device` (`cpu`/`cuda`) + `compute_type` with automatic CPU fallback, `custom_vocabulary`, and `~/.config/zavox/corrections.json` post-processing overrides.
- **Docs**: Added `SECURITY.md` and `Permissions & Privacy` documentation.
