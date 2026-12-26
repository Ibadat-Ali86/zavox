"""Unit tests for Windows backend modules (runnable on Linux and Windows CI)."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from zavox.audio import MIN_CHUNK_BYTES, AudioCaptureError
from zavox.config import ALLOWED_HOTKEYS, default_config_dir
from zavox.protocols import KEY_PRESS, KEY_RELEASE, KEY_REPEAT, HotkeyError
from zavox.windows.audio import WindowsAudioRecorder
from zavox.windows.hotkey import (
    KEY_NAME_TO_PYNPUT_ATTR,
    WindowsHotkeyMonitor,
    matches_key_attr,
    resolve_pynput_attr,
)
from zavox.windows.paste import deliver_transcript


def test_default_config_dir_windows_uses_appdata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", "/tmp/fake-appdata")
    assert default_config_dir() == Path("/tmp/fake-appdata") / "zavox"


def test_all_allowed_hotkeys_mapped_for_windows() -> None:
    assert set(KEY_NAME_TO_PYNPUT_ATTR.keys()) == set(ALLOWED_HOTKEYS)
    assert resolve_pynput_attr("KEY_RIGHTALT") == "alt_r"
    with pytest.raises(HotkeyError):
        resolve_pynput_attr("KEY_INVALID_999")


def test_matches_key_attr_handles_alt_gr_alias() -> None:
    alt_r = types.SimpleNamespace(name="alt_r")
    alt_gr = types.SimpleNamespace(name="alt_gr")
    key_a = types.SimpleNamespace(name="a")
    assert matches_key_attr(alt_r, "alt_r") is True
    assert matches_key_attr(alt_gr, "alt_r") is True
    assert matches_key_attr(key_a, "alt_r") is False


async def test_windows_hotkey_hold_and_toggle_modes() -> None:
    events: list[str] = []

    async def on_press() -> None:
        events.append("press")

    async def on_release() -> None:
        events.append("release")

    alt_r = types.SimpleNamespace(name="alt_r")
    other = types.SimpleNamespace(name="b")

    monitor = WindowsHotkeyMonitor("KEY_RIGHTALT", on_press=on_press, on_release=on_release)
    await monitor.handle_key_event(other, KEY_PRESS)
    await monitor.handle_key_event(alt_r, KEY_RELEASE)
    await monitor.handle_key_event(alt_r, KEY_PRESS)
    await monitor.handle_key_event(alt_r, KEY_REPEAT)
    await monitor.handle_key_event(alt_r, KEY_PRESS)
    await monitor.handle_key_event(alt_r, KEY_RELEASE)
    assert events == ["press", "release"]

    events.clear()
    monitor.set_activation_mode("toggle")
    await monitor.handle_key_event(alt_r, KEY_PRESS)
    await monitor.handle_key_event(alt_r, KEY_RELEASE)
    await monitor.handle_key_event(alt_r, KEY_PRESS)
    await monitor.handle_key_event(alt_r, KEY_RELEASE)
    assert events == ["press", "release"]


async def test_windows_audio_recorder_lifecycle_and_chunk_flush() -> None:
    chunks: list[np.ndarray] = []

    async def on_chunk(chunk: np.ndarray) -> None:
        chunks.append(chunk)

    fake_stream = MagicMock()
    fake_sd = types.SimpleNamespace(RawInputStream=MagicMock(return_value=fake_stream))

    recorder = WindowsAudioRecorder(
        max_duration_seconds=30.0,
        min_duration_seconds=0.25,
        on_chunk=on_chunk,
    )
    with patch.dict(sys.modules, {"sounddevice": fake_sd}):
        await recorder.start()
        assert recorder.is_recording is True

        # Ingest silent buffer >= MIN_CHUNK_BYTES to trigger adaptive flush.
        recorder.ingest_pcm(bytes(MIN_CHUNK_BYTES + 1024))
        await asyncio.sleep(0.02)
        assert len(chunks) == 1

        tail = await recorder.stop()
        assert tail is not None
        assert recorder.is_recording is False
        fake_stream.stop.assert_called_once()
        fake_stream.close.assert_called_once()


async def test_windows_audio_recorder_missing_sounddevice_raises() -> None:
    recorder = WindowsAudioRecorder()
    with patch.dict(sys.modules, {"sounddevice": None}), pytest.raises(AudioCaptureError):
        await recorder.start()


async def test_windows_audio_recorder_short_clip_returns_none() -> None:
    fake_stream = MagicMock()
    fake_sd = types.SimpleNamespace(RawInputStream=MagicMock(return_value=fake_stream))
    recorder = WindowsAudioRecorder(min_duration_seconds=0.25)
    with patch.dict(sys.modules, {"sounddevice": fake_sd}):
        await recorder.start()
        recorder.ingest_pcm(b"\x00\x00" * 100)
        assert await recorder.stop() is None


def test_deliver_transcript_copy_paste_and_submit() -> None:
    fake_pyperclip = types.SimpleNamespace(copy=MagicMock())
    fake_ctrl = MagicMock()
    fake_keyboard = types.SimpleNamespace(
        Controller=MagicMock(return_value=fake_ctrl),
        Key=types.SimpleNamespace(ctrl_l="ctrl_l", enter="enter"),
    )
    fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard)

    with (
        patch.dict(sys.modules, {"pyperclip": fake_pyperclip, "pynput": fake_pynput}),
        patch("zavox.windows.paste.time.sleep"),
    ):
        assert deliver_transcript("   ") is False
        assert deliver_transcript("hello", auto_paste=False) is True
        fake_pyperclip.copy.assert_called_with("hello")
        fake_ctrl.press.assert_not_called()

        assert deliver_transcript("deploy now", auto_paste=True, auto_submit=True) is True
        assert fake_ctrl.press.call_args_list[0].args == ("ctrl_l",)
        assert fake_ctrl.press.call_args_list[1].args == ("v",)
        assert fake_ctrl.press.call_args_list[2].args == ("enter",)


async def test_windows_hotkey_start_uses_pynput_listener() -> None:
    fake_listener = MagicMock()
    fake_keyboard = types.SimpleNamespace(Listener=MagicMock(return_value=fake_listener))
    fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard)
    monitor = WindowsHotkeyMonitor(
        "KEY_RIGHTALT",
        on_press=AsyncMock(),
        on_release=AsyncMock(),
    )
    with patch.dict(sys.modules, {"pynput": fake_pynput}):
        assert await monitor.start() == 1
        fake_listener.start.assert_called_once()
        await monitor.stop()
        fake_listener.stop.assert_called_once()
