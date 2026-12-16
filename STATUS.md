# Zavox Project Status

Last updated: 2026-12-16

## Completed

### Core Engineering & Rebrand
- [x] **Rebrand (`whisper-ptt` → `zavox`)**: Renamed Python package (`daemon/src/zavox/`), GNOME Shell extension UUID (`zavox@ibadat-ali86.github.io`), GSettings schema (`org.gnome.shell.extensions.zavox`), D-Bus service (`com.github.ibadatali86.Zavox`), systemd unit (`systemd/zavox.service`), and GitHub repository (`https://github.com/Ibadat-Ali86/zavox`).
- [x] **GNOME Shell 46 / 47 / 48 metadata**: Declared `"shell-version": ["46", "47", "48"]` in `metadata.json` and tested live on GNOME Shell 46 (Ubuntu 24.04 Wayland).
- [x] **Wayland / X11 Hold-to-Talk & Auto-Paste**: `evdev` press/release detection, `St.Clipboard` (`CLIPBOARD` + `PRIMARY`), and staggered `Clutter.VirtualInputDevice.notify_key` (`Ctrl+V` for IDEs/browsers, `Ctrl+Shift+V` for terminals).
- [x] **Toggle Mode & Extended Duration**: Added `activation_mode` (`hold` | `toggle`) and `max-recording-seconds` (`60s`–`300s`) in GSettings, Preferences, D-Bus `SetConfig`, and `AudioRecorder.set_max_duration()`.
- [x] **Multilingual → English Translation**: Supports `auto`, `ur`, `hi`, `pa`, `ps`, `sd`, `ar`, `en`; Hinglish + AI-coding `initial_prompt`; `small` (fast CPU default), `medium`, and opt-in `large-v3` / `large-v3-turbo`.
- [x] **Streaming Performance Optimization**: Pause-aware background chunked transcription (`AudioRecorder.on_chunk` + `ZavoxController` worker) with `context_prefix` continuity (~4.73s post-release wait on an 80s voiceover).
- [x] **Optional CUDA GPU Acceleration**: `device` (`cpu` / `cuda`) and `compute_type` (`int8` / `float16` / `float32`) with automatic CPU fallback and `ErrorOccurred` notification.
- [x] **Custom Vocabulary & Word Corrections**: `custom_vocabulary` (up to 50 terms in `initial_prompt`) and `~/.config/zavox/corrections.json` whole-word overrides (`apply_corrections`), editable in GNOME Preferences.
- [x] **Trust, Security & CI**: Added `SECURITY.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `Permissions & Privacy` section in `README.md`, 46 passing tests (`pytest`), `ruff`, strict `mypy`, and green GitHub Actions CI (`dbus-run-session`).
- [x] **Initial GitHub Release**: Tagged and published `v0.1.0` (`https://github.com/Ibadat-Ali86/zavox/releases/tag/v0.1.0`).

---

## Remaining

### Release & Distribution (Manual / External Accounts)
- [ ] **Publish `zavox` to PyPI** (`cd /home/ibadat/.gemini/antigravity/scratch/whisper-ptt && uv build && uv publish --token <PYPI_TOKEN>`).
- [ ] **Record Demo Video & GIF**: Capture a 20–30s continuous take (Hold Right Alt → Hinglish speech → auto-pasted English in an AI agent), export MP4 + `assets/demo.gif`, and replace the placeholder in `README.md`.
- [ ] **Submit to `extensions.gnome.org`**: Pack `extension/zavox@ibadat-ali86.github.io` with `gnome-extensions pack` and upload for review.
- [ ] **Create & Push AUR `PKGBUILD`**: Package `zavox` for Arch Linux (`ssh://aur@aur.archlinux.org/zavox.git`).
- [ ] **Test on GNOME 47 / 48 Session**: Smoke-test `extension.js` (`notify_key`, `St.Clipboard`) on a Fedora 41 / Ubuntu 24.10+ VM.
- [ ] **Public Launch Posts**: Share MP4-led demo on `@deepfx_ai` / `@explainable_ai`, `r/gnome`, `r/linux`, `r/unixporn`, Show HN (once `extensions.gnome.org` is live or in review), and write up the Wayland `evdev` + `notify_key` architecture on `dev.to`.

### Future Feature Backlog (Optional Post-v0.1.0)
- [ ] **System audio ducking** while recording (pause/lower media playback during capture).
- [ ] **Spoken punctuation & snippets/macros** (e.g., `"new paragraph"`, saved prompt preambles).
- [ ] **Local transcript history** (optional opt-in last-N clips re-paste).
- [ ] **Non-GNOME desktop support** (KDE Plasma, Hyprland, plain X11).
