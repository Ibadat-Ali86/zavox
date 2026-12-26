"""Platform-agnostic protocols and shared hotkey exception/event constants."""

from __future__ import annotations

from typing import Protocol

import numpy as np

KEY_RELEASE = 0
KEY_PRESS = 1
KEY_REPEAT = 2


class HotkeyError(RuntimeError):
    """Raised when a hotkey monitor cannot start or resolve a key name."""


class AudioRecorderProtocol(Protocol):
    """Common async contract for Linux (parecord) and Windows (sounddevice) recorders."""

    @property
    def is_recording(self) -> bool: ...

    def set_max_duration(self, max_duration_seconds: float) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> np.ndarray | None: ...

    async def cancel(self) -> None: ...


class HotkeyMonitorProtocol(Protocol):
    """Common async contract for Linux (evdev) and Windows (pynput) hotkey monitors."""

    @property
    def key_name(self) -> str: ...

    @property
    def activation_mode(self) -> str: ...

    def set_activation_mode(self, mode: str) -> None: ...

    async def set_hotkey(self, key_name: str) -> int: ...

    async def start(self) -> int: ...

    async def stop(self) -> None: ...
