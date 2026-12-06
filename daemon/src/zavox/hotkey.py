"""Global Wayland/X11 push-to-talk hotkey monitor using Linux evdev."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

import evdev
from evdev import ecodes

logger = logging.getLogger(__name__)

KEY_RELEASE = 0
KEY_PRESS = 1
KEY_REPEAT = 2

InputDev = evdev.InputDevice[str]


class HotkeyError(RuntimeError):
    """Raised when no input device is readable or hotkey cannot be resolved."""


def resolve_keycode(key_name: str) -> int:
    """Resolve an evdev KEY_* name into its integer kernel keycode."""
    code = ecodes.ecodes.get(key_name)
    if not isinstance(code, int):
        raise HotkeyError(f"Unknown evdev key name: {key_name!r}")
    return code


def discover_devices_for_key(target_keycode: int) -> list[InputDev]:
    """Return readable input devices supporting the target EV_KEY keycode."""
    matched: list[InputDev] = []
    for path in evdev.list_devices():
        device: InputDev | None = None
        try:
            device = evdev.InputDevice(path)
            caps = device.capabilities()
            supported_keys = caps.get(ecodes.EV_KEY, [])
            if target_keycode in supported_keys:
                matched.append(device)
                device = None
        except (OSError, PermissionError):
            continue
        finally:
            if device is not None:
                with contextlib.suppress(OSError):
                    device.close()
    return matched


class HotkeyMonitor:
    """Monitors matching evdev keyboards in hold-to-talk or toggle activation mode."""

    def __init__(
        self,
        key_name: str,
        on_press: Callable[[], Awaitable[object]],
        on_release: Callable[[], Awaitable[object]],
        activation_mode: str = "hold",
        is_recording: Callable[[], bool] | None = None,
    ) -> None:
        self._key_name = key_name
        self._keycode = resolve_keycode(key_name)
        self._on_press = on_press
        self._on_release = on_release
        self._activation_mode = activation_mode
        self._is_recording = is_recording
        self._devices: list[InputDev] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._pressed = False
        self._toggle_active = False
        self._lock = asyncio.Lock()

    @property
    def key_name(self) -> str:
        """Return currently active evdev key name."""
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
        """Open matching keyboard devices and start async event loops."""
        async with self._lock:
            await self._stop_locked()
            self._devices = discover_devices_for_key(self._keycode)
            if not self._devices:
                raise HotkeyError(
                    f"No readable /dev/input/event* devices support {self._key_name}. "
                    "Ensure user is in the 'input' group."
                )

            self._tasks = [
                asyncio.create_task(self._watch_device(dev)) for dev in self._devices
            ]
            logger.info(
                "Monitoring %d input device(s) for %s (%s)",
                len(self._devices),
                self._key_name,
                self._activation_mode,
                extra={"operation": "hotkey_start"},
            )
            return len(self._devices)

    async def set_hotkey(self, key_name: str) -> int:
        """Switch monitored hotkey cleanly without restarting the daemon."""
        new_code = resolve_keycode(key_name)
        if key_name == self._key_name and self._tasks:
            return len(self._devices)

        self._key_name = key_name
        self._keycode = new_code
        self._pressed = False
        self._toggle_active = False
        return await self.start()

    async def stop(self) -> None:
        """Cancel device watch tasks and close all input device file descriptors."""
        async with self._lock:
            await self._stop_locked()

    async def handle_key_event(self, code: int, value: int) -> None:
        """Process a single EV_KEY event according to hold or toggle mode."""
        if code != self._keycode or value == KEY_REPEAT:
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

    async def _watch_device(self, device: InputDev) -> None:
        try:
            async for event in device.async_read_loop():
                if event.type == ecodes.EV_KEY:
                    await self.handle_key_event(event.code, event.value)
        except asyncio.CancelledError:
            raise
        except OSError as exc:
            logger.warning(
                "Input device %s disconnected or unreadable: %s",
                getattr(device, "path", "unknown"),
                exc,
                extra={"operation": "hotkey_device_lost"},
            )

    async def _stop_locked(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()

        for dev in self._devices:
            self._close_device(dev)
        self._devices.clear()
        self._pressed = False
        self._toggle_active = False

    @staticmethod
    def _close_device(device: InputDev) -> None:
        with contextlib.suppress(OSError):
            device.close()
