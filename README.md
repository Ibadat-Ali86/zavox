# Zavox

[![CI](https://github.com/Ibadat-Ali86/zavox/actions/workflows/ci.yml/badge.svg)](https://github.com/Ibadat-Ali86/zavox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![GNOME 46+](https://img.shields.io/badge/GNOME-46%20%E2%80%93%2050-4A86CF.svg)](#install)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](#install)

> **Zavox** is the Linux dictation tool that works like a walkie-talkie — hold a key, speak any of **100 languages** (Urdu, Hindi, Hinglish, Arabic, Bengali, Spanish, Chinese, …), and it auto-pastes clean English (or the original text) wherever your cursor is. Built for talking to AI coding agents.

*(Demo GIF placeholder — add a 20–30s screen recording showing Right Alt hold → spoken Urdu/Hindi/Hinglish → live partial text in the status pill → auto-pasted English in an AI coding agent.)*

## Why Zavox

- **Hold-to-talk (and toggle)** — true push-to-talk key press/release on Wayland & X11, plus optional press-to-start/stop toggle mode for longer clips (up to 5 minutes).
- **Auto-paste anywhere** — pastes directly into your active AI agent, IDE, browser, or terminal (`Ctrl+V` in Electron/browsers, `Ctrl+Shift+V` in terminals), not just to the clipboard.
- **100 world languages → English translation** — every language the Whisper model supports ([canonical manifest](languages.json)): `X → English` translation or keep the original text, using local `faster-whisper`.
- **Noise-robust capture** — high-pass rumble filtering, adaptive noise-floor pause detection, Silero VAD, and Whisper-echo hallucination filtering keep transcripts clean in noisy rooms.
- **Live partial transcripts** — completed speech chunks are shown in the status pill and auto-paste queue while you are still talking, so perceived latency drops to near zero.
- **Built for AI coding agents** — custom vocabulary hints (`initial_prompt`) and exact word-correction overrides (`corrections.json`) keep technical terms and project names accurate.

```mermaid
flowchart LR
    K["Hotkey Hold / Toggle (evdev)"] --> D["zavox-daemon (systemd --user)"]
    A["Microphone (parecord 16kHz RAM)"] --> D
    D --> W["faster-whisper (100 languages · high-pass filter + Silero VAD · CPU int8 or CUDA)"]
    D <-- "Session D-Bus (com.github.ibadatali86.Zavox)" --> E["GNOME Shell Extension (46–50)"]
    E --> P["Animated Pill OSD with Live Partials & Top-Bar Menu"]
    E --> C["St.Clipboard + Clutter Virtual Keyboard Paste"]
    C --> T["AI Agent / IDE / Terminal / Browser"]
```

## Install

**Supported platforms:** GNOME Shell 46–50 on any Linux distribution. Developed and live-tested on Ubuntu 24.04 (GNOME 46, Wayland); 47–50 are declared and CI-checked, with a live smoke test pending (see [STATUS.md](STATUS.md)).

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
- **Spoken Language & Output Mode**: `Auto-detect` or any of **100 Whisper languages** (searchable in Preferences) with `Translate to English` (default) or `Transcribe original language`.
- **Microphone & Noise**: `High-pass noise filter` (on by default; removes rumble below 80 Hz) and `Pause detection window` (100–2000 ms VAD silence tuning for noisy rooms).
- **Custom Vocabulary & Corrections**: Bias Whisper with up to 50 technical terms (`custom_vocabulary`) and define exact misheard → intended replacements in `~/.config/zavox/corrections.json`.

### Languages

Zavox ships a single canonical manifest ([`languages.json`](languages.json)) covering **all 100 languages defined by the Whisper tokenizer** — the original 99 plus Cantonese (`yue`), added with `large-v3`. Tier 1 covers the ~35 most-spoken languages on Earth (Arabic, Bengali, Cantonese, Chinese, English, French, German, Gujarati, Hindi, Indonesian, Italian, Japanese, Javanese, Kannada, Korean, Malay, Marathi, Pashto, Persian, Polish, Portuguese, Punjabi, Russian, Sindhi, Spanish, Swahili, Tagalog, Tamil, Telugu, Thai, Turkish, Ukrainian, Urdu, Vietnamese); Tiers 2–3 cover major regional and long-tail languages. Both the daemon allowlist and the extension picker are generated from that manifest, so adding a language is a one-file change plus `uv run python scripts/gen_languages.py`. Accuracy per language follows Whisper's training data: high-resource languages (es, fr, de, hi, ar, …) are strong; low-resource ones (ps, sd, …) benefit from `medium`/`large-v3` models.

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
