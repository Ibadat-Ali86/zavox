# Zavox Roadmap

Product direction: the local-first, privacy-preserving dictation tool for Linux —
noise-robust, fast, accurate, in every essential world language, with one-key
delivery into any app (especially AI coding agents).

## v0.2.0 — World Languages & Noise Robustness (current)

- [x] **100 world languages** from a single canonical manifest (`languages.json`):
      every language the Whisper tokenizer defines, tiered by global speaker base,
      with native names and RTL flags. Daemon allowlist and extension picker are
      generated from it, with a CI parity check.
- [x] **Noise robustness**: FFT high-pass rumble filter (default on), adaptive
      noise-floor silence threshold, tunable VAD pause window, Whisper-echo
      hallucination blocklist.
- [x] **Perceived-latency cut**: live `PartialTranscript` streaming to the OSD pill;
      partial-on-error delivery so a failed chunk never discards a dictation.
- [x] **Chunking bug fix** (force-flush bytes-vs-seconds) and auto CPU thread
      detection.
- [x] Packaging hygiene: `requires-python >= 3.12`, GNOME 46–50 metadata, STATUS.md
      hygiene, Trusted Publishing instructions.

## v0.3.0 — Measured Accuracy & Speed

- [ ] **Evaluation harness**: reference-clip set per Tier-1 language + WER/CER
      scoring script; publish honest per-language accuracy numbers in the README.
- [ ] **Benchmark CLI**: `zavox-benchmark` reporting real-time factor (RTF) per
      model/device, so performance regressions are measurable in CI.
- [ ] **Opt-in batched inference** via `BatchedInferencePipeline` (quality-validated
      against the sequential pipeline before it can become default).
- [ ] **Detected-language surfacing**: show Whisper's detected language and
      confidence in the OSD for `auto` mode; optional confidence gate before paste.
- [ ] **Adaptive VAD calibration**: auto-tune `vad-min-silence-ms` from measured
      ambient noise on session start.

## v0.4.0 — Input Trust & Broader Desktops

- [ ] **Reduce `input` group friction**: evaluate a shipped udev rule (`uaccess`) or
      a GNOME-native keybinding fallback (toggle-only) so installation works
      without `usermod`.
- [ ] **KDE Plasma / Hyprland / sway adapters**: same daemon, alternative
      desktop-integration frontends (Klipper paste, wtype/virtual-keyboard).
- [ ] **AMD / Vulkan GPU guidance**: document or integrate alternative engines
      (e.g. whisper.cpp Vulkan) for non-NVIDIA acceleration.

## v1.0.0 — Distribution Grade

- [ ] **extensions.gnome.org**: reviewed and published.
- [ ] **PyPI**: Trusted Publishing, `uv tool install zavox`.
- [ ] **AUR + Launchpad PPA**: distro packages beyond the install script.
- [ ] **Debian archive path**: drive packaging of `ctranslate2` / `faster-whisper`
      upstream (RFP/ITP) so `apt install zavox` becomes possible.
- [ ] **i18n**: `po/` scaffolding so the extension UI itself is translatable.
- [ ] **Man page, shell completions, docs site**.

## Contribution Funnel (always open)

- `good first issue`: add a Tier-2 language entry, extend the WER harness,
  add a hallucination phrase for your language, terminal WM class additions.
- `help wanted`: non-GNOME desktop adapters, benchmark infrastructure.
- Language requests: file an issue using the "language support" template;
  PRs against `languages.json` are small and reviewed fast.
