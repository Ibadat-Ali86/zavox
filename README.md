<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/zavox-dark.svg">
    <img src="assets/zavox-light.svg" alt="Zavox" width="290">
  </picture>
</p>

<p align="center">
  <strong>Speak in your own language. Get an English prompt at your cursor.</strong><br>
  Voice dictation for Linux and Windows, powered by Whisper.
</p>

<p align="center">
  <a href="#install">Install</a> &nbsp;·&nbsp;
  <a href="#first-dictation">First dictation</a> &nbsp;·&nbsp;
  <a href="#privacy">Privacy</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<p align="center"><img src="assets/zavox-demo.gif" alt="Animated Zavox demo preview" width="100%"></p>

<p align="center">
  <a href="assets/zavox-demo.mp4">Play the full one-minute demo</a> &nbsp;·&nbsp;
  <a href="assets/zavox-en.srt">Captions</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT</a>
</p>

You know what you want your coding agent to do. Why stop to translate it, switch apps and type it all over again?

On Linux, hold <kbd>Right Alt</kbd>, speak naturally and release. Your words appear in the field you were already using. Turn off translation to keep the original language.

## Install

| Platform | How to get Zavox |
| --- | --- |
| **Linux** | Use the [terminal commands below](#linux). The tagged release supports GNOME Shell 46–48 on Wayland and X11. |
| **Windows** | Available separately. The upcoming Zavox website will offer downloads for your system architecture and Windows command-line setup instructions. |

### Linux

Use [v0.1.0](https://github.com/Ibadat-Ali86/zavox/releases/tag/v0.1.0) for the Linux install. The film also previews the [100-language picker](#languages) in development.

You need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) with Python 3.12, a systemd user session, `parecord` (`pulseaudio-utils` on Ubuntu), `glib-compile-schemas` and `gnome-extensions`. The first launch downloads a Whisper model. A CPU is enough.

1. **Get the release and install it for your user.** Run the installer as your regular account.

   ```bash
   git clone --depth 1 --branch v0.1.0 https://github.com/Ibadat-Ali86/zavox.git
   cd zavox
   ./scripts/install.sh
   ```

2. **Enable the global shortcut.** Skip this command if you already have input access. Otherwise, review the [permission details](#privacy) before adding your account to the `input` group.

   ```bash
   sudo usermod -aG input "$USER"
   ```

3. **Log out and back in.** Then enable the extension and check its status.

   ```bash
   gnome-extensions enable zavox@ibadat-ali86.github.io
   gnome-extensions info zavox@ibadat-ali86.github.io
   ```

### Windows 10 / 11

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/getting-started/installation/). Run in PowerShell:

```powershell
git clone https://github.com/Ibadat-Ali86/zavox.git
cd zavox
.\scripts\install.ps1
```

This installs Zavox into `%LOCALAPPDATA%\zavox`, adds a Startup launcher, and runs a system-tray icon (`sounddevice` + `pynput` + `pyperclip` + `pystray`). Customize hotkey, model, language, or vocabulary in `%APPDATA%\zavox\config.json` and `%APPDATA%\zavox\corrections.json`. To uninstall: `.\scripts\uninstall.ps1`.

## First dictation

Open a blank note and click the **microphone** in the GNOME top bar. Leave **Translate to English** and **Auto-paste on release** on. Put the cursor in the note, hold <kbd>Right Alt</kbd> and try the example from the film.

| Say this | Zavox pastes |
| --- | --- |
| Login page pe dark mode add karo. | Add dark mode to the login page. |
| Is function ke liye tests likho. | Write tests for this function. |

Release the key and review the text. Translation can vary with the model and recording. **Auto-press Enter** is off by default, so you can check a prompt or terminal command before sending it.

## Languages

The Linux release offers automatic detection and manual selection for **Arabic, English, Hindi, Pashto, Punjabi, Sindhi and Urdu**. Try automatic detection for mixed Hindi and English.

The [development version](CHANGELOG.md) expands the picker to [100 languages](languages.json), adds live partial transcripts and filters low-frequency noise. Its extension targets GNOME 46–50. See [testing status](STATUS.md) before trying newer GNOME versions.

<details>
<summary><strong>Shortcuts, vocabulary and model settings</strong></summary>

Open **Preferences** from the top-bar microphone.

| To do this | Change this setting |
| --- | --- |
| Keep the words you spoke | Turn off **Translate to English**. |
| Review text before pasting | Turn off **Auto-paste on release**. The transcript stays on the clipboard. |
| Dictate a longer note | Choose **Toggle** to start and stop with a tap. The default limit is two minutes, adjustable up to five. |
| Keep Right Alt for typing | Choose another trigger, such as <kbd>Right Ctrl</kbd> or <kbd>F8</kbd>. |
| Improve project names | Add up to 50 terms to **Custom Vocabulary**. Use **Word Corrections** for recurring mistakes, such as `{"zavoks": "Zavox"}`. |
| Reduce CPU load | Try the multilingual `small` model. The release defaults to `medium`. English-only models cannot translate. |
| Use an NVIDIA GPU | With cuBLAS and cuDNN installed, select **NVIDIA CUDA** and `float16`. If model loading fails on CUDA, Zavox retries on CPU with `int8`. |

</details>

## Privacy

On Linux, Zavox captures audio in memory and runs [faster-whisper](https://github.com/SYSTRAN/faster-whisper) locally. After the model is downloaded, dictation works offline. Zavox puts the transcript on the clipboard and in the primary selection. Clipboard managers can retain it, and destination apps may send it to their own services.

**Why the input permission matters.** Hold-to-talk needs both the press and release of a key. The [hotkey listener](daemon/src/zavox/hotkey.py) reads Linux input events and filters for the configured key. Membership in the `input` group gives processes running as your user broader access to keyboard events. Only grant it on a machine where that access is appropriate.

<details>
<summary><strong>How the Linux components work together</strong></summary>

The [user service](systemd/zavox.service) starts the Python daemon. It captures [microphone audio](daemon/src/zavox/audio.py) and runs [transcription or translation](daemon/src/zavox/transcriber.py). The [GNOME extension](extension/zavox@ibadat-ali86.github.io/extension.js) receives the result over session D-Bus and handles the status indicator, clipboard and paste shortcut.

</details>

## Troubleshooting

<details>
<summary><strong>The microphone is missing or the shortcut does nothing</strong></summary>

Check your session, permissions and service. If you just installed Zavox or changed groups, log out and back in first.

```bash
gnome-shell --version
id -nG
gnome-extensions info zavox@ibadat-ali86.github.io
systemctl --user status zavox.service
journalctl --user -u zavox.service -n 50 --no-pager
```

If GNOME reports a duplicate `LANGUAGE_OPTIONS` declaration on a development checkout, use the [tagged release](#linux) in a fresh directory. The first run may also need time to download the model.

</details>

<details>
<summary><strong>Text reaches the clipboard but does not appear in the app</strong></summary>

Check **Auto-paste on release** and keep the destination focused. Try pasting manually with <kbd>Ctrl</kbd> + <kbd>V</kbd> or, in a terminal, <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>V</kbd>.

</details>

<details>
<summary><strong>Uninstall Zavox</strong></summary>

From the cloned repository, run the uninstall script.

```bash
./scripts/uninstall.sh
```

It removes the user service, daemon and extension. It preserves `~/.config/zavox` and leaves your group memberships unchanged.

</details>

## Help improve Zavox

If Zavox saves you a trip to a translator, **star the repository** to help other multilingual developers find it.

[Report a bug](https://github.com/Ibadat-Ali86/zavox/issues/new) with your GNOME version, language, model and a short example you can share. For security issues, follow the [private reporting guide](SECURITY.md).

[Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
