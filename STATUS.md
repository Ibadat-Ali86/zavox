# Zavox Project Status

Last updated: 2026-12-16

## Completed

### Core Engineering & Rebrand
- [x] **Rebrand (`whisper-ptt` → `zavox`)**: Renamed Python package (`daemon/src/zavox/`), GNOME Shell extension UUID (`zavox@ibadat-ali86.github.io`), GSettings schema (`org.gnome.shell.extensions.zavox`), D-Bus service (`com.github.ibadatali86.Zavox`), systemd unit (`systemd/zavox.service`), and GitHub repository (`https://github.com/Ibadat-Ali86/zavox`).
- [x] **Wayland / X11 Hold-to-Talk & Auto-Paste**: `evdev` press/release detection, `St.Clipboard` (`CLIPBOARD` + `PRIMARY`), and staggered `Clutter.VirtualInputDevice.notify_key` (`Ctrl+V` for IDEs/browsers, `Ctrl+Shift+V` for terminals).
- [x] **Toggle Mode & Extended Duration**: `activation_mode` (`hold` | `toggle`) and `max-recording-seconds` (`60s`–`300s`) across GSettings, Preferences, D-Bus `SetConfig`, and `AudioRecorder.set_max_duration()`.
- [x] **Optional CUDA GPU Acceleration**: `device` (`cpu` / `cuda`) and `compute_type` (`int8` / `float16` / `float32`) with automatic CPU fallback and `ErrorOccurred` notification.
- [x] **Custom Vocabulary & Word Corrections**: `custom_vocabulary` (up to 50 terms) and `~/.config/zavox/corrections.json` whole-word overrides, editable in GNOME Preferences.
- [x] **Trust, Security & CI**: `SECURITY.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `Permissions & Privacy` docs, pytest suite, `ruff`, strict `mypy`, and green GitHub Actions CI (`dbus-run-session`).

### World Languages & Noise Robustness (v0.2.0)
- [x] **100-World-Language Manifest**: `languages.json` (tiered, RTL-flagged, native names) is the single source of truth; `scripts/gen_languages.py` generates the daemon allowlist (`languages_data.py`) and the extension picker (`languages_gen.js`), with a CI drift check. Covers every language the Whisper tokenizer defines (the original 99 plus `yue`).
- [x] **Per-language prompting**: spoken-language line injected into `initial_prompt` for specific-language dictation.
- [x] **Noise robustness**: FFT high-pass rumble filter (default on), adaptive noise-floor silence threshold for chunk flushing, tunable `vad-min-silence-ms` (100–2000 ms), and Whisper-echo hallucination blocklist.
- [x] **Live partial transcripts**: `PartialTranscript` D-Bus signal surfaces completed chunk text in the OSD pill while still recording.
- [x] **Partial-on-error delivery**: a failed chunk no longer discards the dictation — successful chunks are delivered with a `partial_transcription` notice.
- [x] **Chunking bug fix**: force-flush comparison used a bytes-vs-seconds constant (`MAX_CHUNK_SECONDS`), causing every chunk to flush at exactly 10 s; now correctly waits up to 20 s for a natural pause.
- [x] **Auto CPU threads**: `cpu_threads = 0` auto-detects from the CPU affinity mask.
- [x] **Packaging hygiene**: `requires-python` un-pinned to `>=3.12`; GNOME `shell-version` extended to 46–50 (49/50 pending live smoke test — see Remaining); `STATUS.md` local paths and token-based publish instructions removed (PyPI publishing uses Trusted Publishing OIDC).

---

## Remaining

### Release & Distribution
- [ ] **Publish `zavox` to PyPI**: `uv build`, then publish via GitHub Actions Trusted Publishing (OIDC) — no API tokens.
- [ ] **Record Demo Video & GIF**: 20–30s take (hold key → speech in a non-English language → auto-pasted English in an AI agent), export MP4 + `assets/demo.gif`.
- [ ] **Submit to `extensions.gnome.org`**: pack the extension and upload for review; document the `zavox-daemon` dependency in the description.
- [ ] **Smoke-test on GNOME 49 / 50**: Fedora / Ubuntu 25.10 VM pass for `notify_key`, `St.Clipboard`, prefs, and schema before relying on the widened `shell-version`.
- [ ] **Create & Push AUR `PKGBUILD`**: `zavox` depending on `python-faster-whisper`.
- [ ] **PPA (Launchpad)**: `.deb` packaging of daemon + extension for Ubuntu users.
- [ ] **Public Launch Posts**: demo-led posts (r/gnome, r/linux, r/unixporn, GNOME Discourse, Show HN, dev.to architecture write-up) once EGO is live.

### Future Feature Backlog
- [ ] **Benchmark CLI + WER harness**: `zavox-benchmark` (RTF per model/language) and a small reference-clip evaluation set per Tier-1 language.
- [ ] **Opt-in batched inference**: `BatchedInferencePipeline` behind a setting (validate quality vs. sequential pipeline first).
- [ ] **Detected-language surfacing**: show Whisper's detected language + confidence in the OSD for `auto` mode.
- [ ] **System audio ducking** while recording.
- [ ] **Spoken punctuation & snippets/macros**.
- [ ] **Local transcript history** (opt-in last-N clips re-paste).
- [ ] **Non-GNOME desktop support** (KDE Plasma, Hyprland, plain X11).
