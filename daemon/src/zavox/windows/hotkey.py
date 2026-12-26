"""Global Windows push-to-talk hotkey monitor using pynput."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from zavox.protocols import KEY_PRESS, KEY_RELEASE, KEY_REPEAT, HotkeyError

logger = logging.getLogger(__name__)


# Canonical mapping from Zavox ALLOWED_HOTKEYS names to pynput keyboard.Key attributes.
KEY_NAME_TO_PYNPUT_ATTR: dict[str, str] = {
    "KEY_RIGHTALT": "alt_r",
    "KEY_RIGHTCTRL": "ctrl_r",
    "KEY_F8": "f8",
    "KEY_F9": "f9",
    "KEY_F10": "f10",
    "KEY_F12": "f12",
    "KEY_PAUSE": "pause",
    "KEY_SCROLLLOCK": "scroll_lock",
    "KEY_CAPSLOCK": "caps_lock",
}


def resolve_pynput_attr(key_name: str) -> str:
    """Resolve a Zavox key name to its pynput keyboard.Key attribute name."""
    attr = KEY_NAME_TO_PYNPUT_ATTR.get(key_name)
    if attr is None:
        raise HotkeyError(f"Unsupported Windows hotkey name: {key_name!r}")
    return attr


def matches_key_attr(event_key: object, target_attr: str) -> bool:
    """Return True if a pynput key event matches the target Key attribute name."""
    name = getattr(event_key, "name", None)
    if isinstance(name, str) and name == target_attr:
        return True
    # Windows AltGr sometimes reports alt_gr instead of alt_r.
    return bool(target_attr == "alt_r" and isinstance(name, str) and name == "alt_gr")


class WindowsHotkeyMonitor:
    """Monitors global Windows keyboard events in hold-to-talk or toggle mode."""

    def __init__(
        self,
        key_name: str,
        on_press: Callable[[], Awaitable[object]],
        on_release: Callable[[], Awaitable[object]],
        activation_mode: str = "hold",
        is_recording: Callable[[], bool] | None = None,
    ) -> None:
        self._key_name = key_name
        self._target_attr = resolve_pynput_attr(key_name)
        self._on_press = on_press
        self._on_release = on_release
        self._activation_mode = activation_mode
        self._is_recording = is_recording
        self._listener: Any | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pressed = False
        self._toggle_active = False

    @property
    def key_name(self) -> str:
        """Return currently active hotkey name."""
        return self._key_name

    @property
    def activation_mode(self) -> str:
        """Return currently active trigger mode ('hold' or 'toggle')."""
        return self._activation_mode

    def set_activation_mode(self, mode: str) -> None:
        """Switch between 'hold' and 'toggle' activation modes."""
        self._activation_mode = mode
        self._pressed = False
        self._toggle_active = False

    async def start(self) -> int:
        """Start the global pynput keyboard listener thread."""
        await self.stop()
        try:
            from pynput import keyboard
        except ImportError as exc:
            raise HotkeyError("pynput is required on Windows (install zavox on win32)") from exc

        self._loop = asyncio.get_running_loop()
        listener = keyboard.Listener(
            on_press=self._on_raw_press,
            on_release=self._on_raw_release,
        )
        listener.start()
        self._listener = listener
        logger.info(
            "Windows hotkey listener active for %s (%s)",
            self._key_name,
            self._activation_mode,
            extra={"operation": "hotkey_start"},
        )
        return 1

    async def set_hotkey(self, key_name: str) -> int:
        """Switch monitored hotkey cleanly without restarting the daemon."""
        new_attr = resolve_pynput_attr(key_name)
        self._key_name = key_name
        self._target_attr = new_attr
        self._pressed = False
        self._toggle_active = False
        return 1 if self._listener is not None else await self.start()

    async def stop(self) -> None:
        """Stop the pynput listener thread if running."""
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                logger.debug("Error stopping pynput listener", exc_info=True)
        self._pressed = False
        self._toggle_active = False

    async def handle_key_event(self, event_key: object, value: int) -> None:
        """Process a single key event according to hold or toggle mode."""
        if not matches_key_attr(event_key, self._target_attr) or value == KEY_REPEAT:
            return

        if self._activation_mode == "toggle":
            if value == KEY_PRESS:
                active = (
                    self._is_recording() if self._is_recording is not None else self._toggle_active
                )
                if active:
                    self._toggle_active = False
                    await self._on_release()
                else:
                    self._toggle_active = True
                    await self._on_press()
            return

        if value == KEY_PRESS and not self._pressed:
            self._pressed = True
            await self._on_press()
        elif value == KEY_RELEASE and self._pressed:
            self._pressed = False
            await self._on_release()

    def _dispatch(self, key: object, value: int) -> None:
        if self._loop is None:
            return
        self._loop.call_soon_threadsafe(
            lambda: asyncio.create_task(self.handle_key_event(key, value))
        )

    def _on_raw_press(self, key: object) -> None:
        if matches_key_attr(key, self._target_attr):
            self._dispatch(key, KEY_PRESS)

    def _on_raw_release(self, key: object) -> None:
        if matches_key_attr(key, self._target_attr):
            self._dispatch(key, KEY_RELEASE)
