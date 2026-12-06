"""Unit tests for evdev hold/toggle hotkey state machine."""

from __future__ import annotations

import pytest
from evdev import ecodes

from zavox.hotkey import (
    KEY_PRESS,
    KEY_RELEASE,
    KEY_REPEAT,
    HotkeyError,
    HotkeyMonitor,
    resolve_keycode,
)


def test_resolve_keycode_valid_and_invalid() -> None:
    assert resolve_keycode("KEY_RIGHTALT") == ecodes.KEY_RIGHTALT
    with pytest.raises(HotkeyError):
        resolve_keycode("KEY_NONEXISTENT_999")


async def test_hotkey_monitor_hold_mode_deduplicates_repeat_and_other_keys() -> None:
    events: list[str] = []

    async def on_press() -> None:
        events.append("press")

    async def on_release() -> None:
        events.append("release")

    monitor = HotkeyMonitor("KEY_RIGHTALT", on_press=on_press, on_release=on_release)
    target = ecodes.KEY_RIGHTALT

    await monitor.handle_key_event(ecodes.KEY_A, KEY_PRESS)
    await monitor.handle_key_event(ecodes.KEY_A, KEY_RELEASE)
    await monitor.handle_key_event(target, KEY_RELEASE)
    await monitor.handle_key_event(target, KEY_PRESS)
    await monitor.handle_key_event(target, KEY_REPEAT)
    await monitor.handle_key_event(target, KEY_PRESS)
    await monitor.handle_key_event(target, KEY_RELEASE)
    await monitor.handle_key_event(target, KEY_RELEASE)

    assert events == ["press", "release"]


async def test_hotkey_monitor_toggle_mode() -> None:
    events: list[str] = []
    recording = False

    async def on_press() -> None:
        nonlocal recording
        recording = True
        events.append("start")

    async def on_release() -> None:
        nonlocal recording
        recording = False
        events.append("stop")

    monitor = HotkeyMonitor(
        "KEY_RIGHTALT",
        on_press=on_press,
        on_release=on_release,
        activation_mode="toggle",
        is_recording=lambda: recording,
    )
    target = ecodes.KEY_RIGHTALT

    await monitor.handle_key_event(target, KEY_PRESS)
    await monitor.handle_key_event(target, KEY_RELEASE)
    await monitor.handle_key_event(target, KEY_PRESS)
    await monitor.handle_key_event(target, KEY_RELEASE)

    assert events == ["start", "stop"]
