# Zavox

[![CI](https://github.com/Ibadat-Ali86/zavox/actions/workflows/ci.yml/badge.svg)](https://github.com/Ibadat-Ali86/zavox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![GNOME 46+](https://img.shields.io/badge/GNOME-46%20%7C%2047%20%7C%2048-4A86CF.svg)](#install)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](#install)

> **Zavox** is the Linux dictation tool that works like a walkie-talkie — hold a key, speak Urdu, Hindi, or Hinglish, and it auto-pastes clean English wherever your cursor is. Built for talking to AI coding agents.

*(Demo GIF placeholder — add a 20–30s screen recording showing Right Alt hold → Hinglish speech → auto-pasted English in an AI coding agent.)*

## Why Zavox

- **Hold-to-talk (and toggle)** — true push-to-talk key press/release on Wayland & X11, plus optional press-to-start/stop toggle mode for longer clips (up to 5 minutes).
- **Auto-paste anywhere** — pastes directly into your active AI agent, IDE, browser, or terminal (`Ctrl+V` in Electron/browsers, `Ctrl+Shift+V` in terminals), not just to the clipboard.
- **Urdu / Hindi / Hinglish → English translation** — translates spoken `ur`, `hi`, `pa`, `ps`, `sd`, `ar`, and mixed Hinglish into clean English using local `faster-whisper`.
- **Built for AI coding agents** — custom vocabulary hints (`initial_prompt`) and exact word-correction overrides (`corrections.json`) keep technical terms and project names accurate.

```mermaid
flowchart LR
    K["Hotkey Hold / Toggle (evdev)"] --> D["zavox-daemon (systemd --user)"]
    A["Microphone (parecord 16kHz RAM)"] --> D
    D --> W["faster-whisper (CPU int8 or CUDA + Silero VAD)"]
    D <-- "Session D-Bus (com.github.ibadatali86.Zavox)" --> E["GNOME Shell Extension (46/47/48)"]
    E --> P["Animated Pill OSD & Top-Bar Menu"]
    E --> C["St.Clipboard + Clutter Virtual Keyboard Paste"]
    C --> T["AI Agent / IDE / Terminal / Browser"]
```

## Install

**Supported platforms:** GNOME Shell 46+ on any Linux distribution (developed and tested on Ubuntu 24.04 Wayland).

**Prerequisites:**
- `uv`, `parecord` (`pulseaudio-utils`), `glib-compile-schemas`, `gnome-extensions`, `systemd`
- Membership in the `input` group for global Wayland key-release detection:
  ```bash
  sudo usermod -aG input "$USER"
  ```
  *(Log out and log back in once if you just added yourself to `input`.)*

```bash
git clone https://github.com/Ibadat-Ali86/zavox.git
cd zavox
./scripts/install.sh
```

> **First-time Wayland note:** GNOME Shell on Wayland only indexes newly added user extensions on session start. After running `./scripts/install.sh` for the first time, **log out and log back in once**, then verify:
>
> ```bash
> gnome-extensions enable zavox@ibadat-ali86.github.io
> gnome-extensions info zavox@ibadat-ali86.github.io
> ```

### Optional: GPU Acceleration (CUDA)

By default, Zavox runs on CPU (`device = "cpu"`, `compute_type = "int8"`). If you have an NVIDIA GPU with system **cuBLAS** and **cuDNN** installed:
1. Open Zavox **Preferences → Hardware Acceleration**.
2. Set **Inference Device** to `NVIDIA CUDA` and **Compute Precision** to `float16`.

If CUDA is unavailable at runtime, Zavox emits a notification and falls back automatically to CPU (`int8`) without crashing.

## Permissions & Privacy

- **Why `input` group access is needed:** GNOME Shell's global keybinding API reports when a key is *pressed* on Wayland, but does not reliably report when it is *released*. True hold-to-talk dictation requires both edges, so Zavox reads raw `/dev/input/event*` events via Linux `evdev`.
- **What Zavox does and does not do:** Zavox watches **only** for your single configured trigger key (`KEY_RIGHTALT` by default). It never logs other keystrokes, never writes microphone audio to disk (audio stays in a bounded RAM buffer), and never sends audio or transcripts over the network.
- **Verify it yourself:** Inspect [`daemon/src/zavox/hotkey.py`](daemon/src/zavox/hotkey.py) and [`daemon/src/zavox/audio.py`](daemon/src/zavox/audio.py) directly, and see [SECURITY.md](SECURITY.md) for vulnerability reporting.

## Configuration

Click the **microphone icon** in your GNOME top bar or open **Preferences** to configure:

- **Trigger Key & Activation Mode**: `Right Alt` (or `Right Ctrl`, `F8`–`F12`, `Pause`, `Scroll Lock`, `Caps Lock`) in `Hold-to-Talk` or `Toggle` mode.
- **Max Recording Duration**: `60s`, `120s` (default), `180s`, or `300s` (5 minutes).
- **Whisper Model**: `small` (default for fast CPU streaming), `medium` (higher accuracy for heavy accents), `base`, `tiny`, or opt-in `large-v3-turbo` / `large-v3`.
- **Spoken Language & Output Mode**: `Auto-detect`, `Urdu (ur)`, `Hindi (hi)`, `Punjabi (pa)`, `Pashto (ps)`, `Sindhi (sd)`, `Arabic (ar)`, `English (en)` with `Translate to English` (default) or `Transcribe original language`.
- **Custom Vocabulary & Corrections**: Bias Whisper with up to 50 technical terms (`custom_vocabulary`) and define exact misheard → intended replacements in `~/.config/zavox/corrections.json`.

## Troubleshooting

- **Check daemon status and logs** (transcripts are never logged):
  ```bash
  systemctl --user status zavox.service
  journalctl --user -u zavox.service -f
  ```
- **Extension not listed after first install:** Log out and log back in once so GNOME Shell Wayland scans `~/.local/share/gnome-shell/extensions/`.
- **Uninstall:**
  ```bash
  ./scripts/uninstall.sh
  ```

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and CI checks, [STATUS.md](STATUS.md) for completed vs. remaining roadmap items, and [CHANGELOG.md](CHANGELOG.md) for release history. Released under the [MIT License](LICENSE).
