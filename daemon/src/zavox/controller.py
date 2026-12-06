"""Core dictation orchestration state machine decoupled from D-Bus."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from zavox.audio import AudioCaptureError, AudioRecorder
from zavox.config import (
    DaemonConfig,
    apply_corrections,
    save_config,
    save_corrections,
    validate_config,
    validate_corrections,
)
from zavox.hotkey import HotkeyError, HotkeyMonitor
from zavox.transcriber import TranscriptionError, WhisperTranscriber

logger = logging.getLogger(__name__)

StateCallback = Callable[[str, str], Awaitable[None]]
TranscriptCallback = Callable[[str], Awaitable[None]]
ErrorCallback = Callable[[str, str], Awaitable[None]]


async def _noop_two(_a: str, _b: str) -> None:
    return None


async def _noop_one(_a: str) -> None:
    return None


class ZavoxController:
    """Coordinates audio capture, faster-whisper inference, corrections, and config."""

    def __init__(
        self,
        config: DaemonConfig,
        recorder: AudioRecorder,
        transcriber: WhisperTranscriber,
        corrections: dict[str, str] | None = None,
        config_path: Path | None = None,
        corrections_path: Path | None = None,
        on_state_changed: StateCallback | None = None,
        on_transcript_ready: TranscriptCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None:
        self._config = config
        self._recorder = recorder
        self._transcriber = transcriber
        self._corrections: dict[str, str] = dict(corrections or {})
        self._config_path = config_path
        self._corrections_path = corrections_path
        self._hotkey_monitor: HotkeyMonitor | None = None
        self._on_state_changed = on_state_changed or _noop_two
        self._on_transcript_ready = on_transcript_ready or _noop_one
        self._on_error = on_error or _noop_two
        self._state = "idle"
        self._last_error = ""
        self._op_lock = asyncio.Lock()

    def attach_hotkey_monitor(self, monitor: HotkeyMonitor) -> None:
        """Attach hotkey monitor so runtime config updates can rebind keys/modes."""
        self._hotkey_monitor = monitor

    @property
    def state(self) -> str:
        """Return current daemon state string."""
        return self._state

    @property
    def config(self) -> DaemonConfig:
        """Return current validated configuration."""
        return self._config

    @property
    def corrections(self) -> dict[str, str]:
        """Return current validated word corrections."""
        return dict(self._corrections)

    @property
    def last_error(self) -> str:
        """Return the most recent error message, or empty string."""
        return self._last_error

    async def prewarm(self) -> None:
        """Preload the configured Whisper model in the background."""
        async with self._op_lock:
            if self._state != "idle":
                return
            await self._set_state("loading", self._config.model_size)
            try:
                await self._transcriber.ensure_loaded()
                self._last_error = ""
            except TranscriptionError as exc:
                self._last_error = str(exc)
                logger.error("Model prewarm failed: %s", exc, extra={"operation": "prewarm"})
                await self._on_error("model_load_error", str(exc))
            finally:
                await self._set_state("idle", self._last_error)

    async def start_recording(self) -> bool:
        """Transition idle -> listening and begin in-memory audio capture."""
        async with self._op_lock:
            if self._state != "idle":
                return False
            try:
                await self._recorder.start()
            except AudioCaptureError as exc:
                self._last_error = str(exc)
                logger.error("Failed to start capture: %s", exc, extra={"operation": "start"})
                await self._on_error("audio_error", str(exc))
                await self._set_state("idle", "")
                return False

            self._last_error = ""
            await self._set_state("listening", "")
            return True

    async def stop_recording(self) -> bool:
        """Stop capture, run inference, apply corrections, emit transcript, and return to idle."""
        async with self._op_lock:
            if self._state != "listening":
                return False

            audio = await self._recorder.stop()
            if audio is None:
                await self._set_state("idle", "")
                return False

            await self._set_state("transcribing", "")
            try:
                raw_text = await self._transcriber.transcribe(audio)
            except TranscriptionError as exc:
                self._last_error = str(exc)
                logger.error("Transcription failed: %s", exc, extra={"operation": "transcribe"})
                await self._on_error("transcription_error", str(exc))
                await self._set_state("idle", "")
                return False

            final_text = apply_corrections(raw_text, self._corrections)
            self._last_error = ""
            await self._on_transcript_ready(final_text)
            await self._set_state("idle", "")
            return True

    async def cancel_recording(self) -> bool:
        """Discard active recording and return immediately to idle."""
        async with self._op_lock:
            if self._state != "listening":
                return False
            await self._recorder.cancel()
            await self._set_state("idle", "")
            return True

    async def update_config(
        self,
        model_size: str,
        hotkey: str,
        language: str,
        task: str = "translate",
        max_recording_seconds: float | None = None,
        activation_mode: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
        custom_vocabulary: list[str] | tuple[str, ...] | None = None,
        corrections: dict[str, str] | None = None,
    ) -> bool:
        """Validate, persist, and apply runtime configuration and corrections."""
        new_cfg = validate_config(
            {
                "model_size": model_size,
                "hotkey": hotkey,
                "language": language,
                "task": task,
                "activation_mode": (
                    activation_mode
                    if activation_mode is not None
                    else self._config.activation_mode
                ),
                "device": device if device is not None else self._config.device,
                "compute_type": (
                    compute_type if compute_type is not None else self._config.compute_type
                ),
                "cpu_threads": self._config.cpu_threads,
                "max_recording_seconds": (
                    max_recording_seconds
                    if max_recording_seconds is not None
                    else self._config.max_recording_seconds
                ),
                "min_recording_seconds": self._config.min_recording_seconds,
                "custom_vocabulary": (
                    list(custom_vocabulary)
                    if custom_vocabulary is not None
                    else list(self._config.custom_vocabulary)
                ),
            }
        )
        new_corrections = (
            validate_corrections(corrections)
            if corrections is not None
            else self._corrections
        )

        async with self._op_lock:
            if self._hotkey_monitor is not None:
                if new_cfg.activation_mode != self._config.activation_mode:
                    self._hotkey_monitor.set_activation_mode(new_cfg.activation_mode)
                if new_cfg.hotkey != self._config.hotkey:
                    try:
                        await self._hotkey_monitor.set_hotkey(new_cfg.hotkey)
                    except HotkeyError as exc:
                        self._last_error = str(exc)
                        await self._on_error("hotkey_error", str(exc))
                        return False

            self._recorder.set_max_duration(new_cfg.max_recording_seconds)
            reload_needed = await self._transcriber.configure(
                new_cfg.model_size,
                new_cfg.language,
                new_cfg.task,
                new_cfg.device,
                new_cfg.compute_type,
                new_cfg.custom_vocabulary,
            )
            self._config = new_cfg
            self._corrections = new_corrections
            save_config(new_cfg, self._config_path)
            if corrections is not None:
                save_corrections(new_corrections, self._corrections_path)

        if reload_needed:
            asyncio.create_task(self.prewarm())
        return True

    async def _set_state(self, state: str, detail: str) -> None:
        self._state = state
        await self._on_state_changed(state, detail)
