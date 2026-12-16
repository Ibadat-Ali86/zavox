"""Session D-Bus interface bridging GNOME Shell extension and ZavoxController."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from dbus_fast import DBusError, ErrorType
from dbus_fast.service import ServiceInterface, dbus_method, dbus_signal

from zavox.config import ConfigError
from zavox.controller import ZavoxController

if TYPE_CHECKING:
    # WHY: dbus-fast requires DBus signature strings ('s', 'b', 'd', 'as', etc.)
    # as runtime annotations; defining them under TYPE_CHECKING keeps mypy strict clean.
    s = str
    b = bool
    d = float
    i = int
    as_ = list[str]
    ss = list[str]
    ssss = list[str]

DBUS_NAME = "com.github.ibadatali86.Zavox"
DBUS_PATH = "/com/github/ibadatali86/Zavox"
DBUS_IFACE = "com.github.ibadatali86.Zavox"


class ZavoxDBusInterface(ServiceInterface):
    """D-Bus service exposing dictation control methods and status signals."""

    def __init__(self, controller: ZavoxController) -> None:
        super().__init__(DBUS_IFACE)
        self._controller = controller

    @dbus_method()
    async def StartRecording(self) -> "b":
        """Start capturing microphone audio."""
        return await self._controller.start_recording()

    @dbus_method()
    async def StopRecording(self) -> "b":
        """Stop capture and transcribe the recorded audio."""
        return await self._controller.stop_recording()

    @dbus_method()
    async def CancelRecording(self) -> "b":
        """Cancel capture without transcribing."""
        return await self._controller.cancel_recording()

    @dbus_method()
    async def GetStatus(self) -> "ssss":
        """Return (state, model_size, hotkey, last_error)."""
        cfg = self._controller.config
        return [
            self._controller.state,
            cfg.model_size,
            cfg.hotkey,
            self._controller.last_error,
        ]

    @dbus_method()
    async def SetConfig(
        self,
        model_size: "s",
        hotkey: "s",
        language: "s",
        task: "s",
        max_recording_seconds: "d",
        activation_mode: "s",
        device: "s",
        compute_type: "s",
        custom_vocabulary: "as",  # type: ignore[valid-type]
        corrections_json: "s",
        noise_filter: "b",
        vad_min_silence_ms: "i",
    ) -> "b":
        """Validate and apply full runtime configuration over D-Bus."""
        try:
            corrections: dict[str, str] | None = None
            if corrections_json.strip():
                parsed = json.loads(corrections_json)
                if not isinstance(parsed, dict):
                    raise ConfigError("corrections_json must decode to a JSON object")
                corrections = parsed
            return await self._controller.update_config(
                model_size=model_size,
                hotkey=hotkey,
                language=language,
                task=task,
                max_recording_seconds=max_recording_seconds,
                activation_mode=activation_mode,
                device=device,
                compute_type=compute_type,
                custom_vocabulary=custom_vocabulary,
                corrections=corrections,
                noise_filter=noise_filter,
                vad_min_silence_ms=vad_min_silence_ms,
            )
        except (ConfigError, json.JSONDecodeError) as exc:
            raise DBusError(ErrorType.INVALID_ARGS, str(exc)) from exc

    @dbus_signal()
    def StateChanged(self, state: "s", detail: "s") -> "ss":
        """Emit state transitions (idle, loading, listening, transcribing)."""
        return [state, detail]

    @dbus_signal()
    def TranscriptReady(self, text: "s") -> "s":
        """Emit transcribed text when inference completes."""
        return text

    @dbus_signal()
    def PartialTranscript(self, text: "s") -> "s":
        """Emit intermediate chunk text while the user is still speaking."""
        return text

    @dbus_signal()
    def ErrorOccurred(self, code: "s", message: "s") -> "ss":
        """Emit structured error notifications to the desktop extension."""
        return [code, message]
