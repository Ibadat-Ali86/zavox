"""In-memory 16 kHz mono PCM audio capture for Windows using sounddevice."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

import numpy as np

from zavox.audio import (
    BYTES_PER_SECOND,
    CHANNELS,
    MAX_CHUNK_BYTES,
    MIN_CHUNK_BYTES,
    SAMPLE_RATE_HZ,
    AudioCaptureError,
    adaptive_silence_threshold,
    duration_seconds_for_bytes,
    is_trailing_silence,
    pcm16_to_float32,
)

logger = logging.getLogger(__name__)


class _StreamProtocol(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...

    def close(self) -> None: ...


class WindowsAudioRecorder:
    """Captures microphone audio via PortAudio/sounddevice with adaptive chunk streaming."""

    def __init__(
        self,
        max_duration_seconds: float = 120.0,
        min_duration_seconds: float = 0.25,
        on_limit_reached: Callable[[], Awaitable[None]] | None = None,
        on_chunk: Callable[[np.ndarray], Awaitable[None]] | None = None,
    ) -> None:
        self._max_bytes = int(max_duration_seconds * BYTES_PER_SECOND)
        self._min_duration_seconds = min_duration_seconds
        self._on_limit_reached = on_limit_reached
        self._on_chunk = on_chunk
        self._stream: _StreamProtocol | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._buffer = bytearray()
        self._total_bytes = 0
        self._limit_triggered = False
        self._lock = asyncio.Lock()

    @property
    def is_recording(self) -> bool:
        """Return True while an active sounddevice input stream is open."""
        return self._stream is not None

    def set_max_duration(self, max_duration_seconds: float) -> None:
        """Update the maximum recording byte cap for subsequent captures."""
        self._max_bytes = int(max_duration_seconds * BYTES_PER_SECOND)

    async def start(self) -> None:
        """Open a 16 kHz mono int16 sounddevice InputStream."""
        async with self._lock:
            if self._stream is not None:
                return

            try:
                import sounddevice as sd
            except ImportError as exc:
                raise AudioCaptureError(
                    "sounddevice is required on Windows (install zavox on win32)"
                ) from exc

            self._loop = asyncio.get_running_loop()
            self._buffer = bytearray()
            self._total_bytes = 0
            self._limit_triggered = False

            try:
                stream = sd.RawInputStream(
                    samplerate=SAMPLE_RATE_HZ,
                    channels=CHANNELS,
                    dtype="int16",
                    callback=self._audio_callback,
                )
                stream.start()
            except Exception as exc:
                raise AudioCaptureError(f"Failed to start microphone stream: {exc}") from exc

            self._stream = stream
            logger.info("Windows audio capture started", extra={"operation": "audio_start"})

    async def stop(self) -> np.ndarray | None:
        """Close the input stream and return remaining float32 tail, or None if too short."""
        async with self._lock:
            stream = self._stream
            self._stream = None

        if stream is None:
            return None

        self._close_stream(stream)
        raw = bytes(self._buffer)
        total = self._total_bytes
        self._buffer = bytearray()
        self._total_bytes = 0
        self._limit_triggered = False

        duration = duration_seconds_for_bytes(total)
        logger.info(
            "Windows audio capture stopped (duration=%.2fs)",
            duration,
            extra={"operation": "audio_stop"},
        )
        if duration < self._min_duration_seconds:
            return None
        return pcm16_to_float32(raw)

    async def cancel(self) -> None:
        """Abort capture immediately and discard any buffered audio."""
        async with self._lock:
            stream = self._stream
            self._stream = None

        if stream is not None:
            self._close_stream(stream)
        self._buffer = bytearray()
        self._total_bytes = 0
        self._limit_triggered = False

    def ingest_pcm(self, pcm_bytes: bytes) -> None:
        """Ingest raw s16le PCM bytes and schedule chunk/limit callbacks safely."""
        if not pcm_bytes or self._limit_triggered:
            return
        remaining = self._max_bytes - self._total_bytes
        if remaining <= 0:
            self._trigger_limit()
            return

        accepted = pcm_bytes[:remaining]
        self._buffer.extend(accepted)
        self._total_bytes += len(accepted)
        self._maybe_flush_chunk()

        if self._total_bytes >= self._max_bytes:
            self._trigger_limit()

    def _audio_callback(
        self,
        indata: bytes,
        _frames: int,
        _time_info: object,
        status: object,
    ) -> None:
        if status:
            logger.debug("Audio input status: %s", status, extra={"operation": "audio_status"})
        pcm = bytes(indata)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self.ingest_pcm, pcm)

    def _maybe_flush_chunk(self) -> None:
        if self._on_chunk is None or self._loop is None:
            return
        buf_len = len(self._buffer)
        if buf_len < MIN_CHUNK_BYTES:
            return

        raw = bytes(self._buffer)
        if buf_len >= MAX_CHUNK_BYTES:
            should_flush = True
        else:
            samples_preview = pcm16_to_float32(raw)
            threshold = adaptive_silence_threshold(samples_preview)
            should_flush = is_trailing_silence(raw, threshold=threshold)

        if not should_flush:
            return

        chunk = pcm16_to_float32(raw)
        self._buffer.clear()
        if chunk.size > 0:
            self._loop.create_task(self._invoke_chunk_callback(chunk))

    def _trigger_limit(self) -> None:
        if self._limit_triggered:
            return
        self._limit_triggered = True
        if self._on_limit_reached is not None and self._loop is not None:
            logger.warning(
                "Maximum recording duration reached; auto-stopping",
                extra={"operation": "audio_cap"},
            )
            self._loop.create_task(self._invoke_limit_callback())

    async def _invoke_chunk_callback(self, chunk: np.ndarray) -> None:
        if self._on_chunk is not None:
            await self._on_chunk(chunk)

    async def _invoke_limit_callback(self) -> None:
        if self._on_limit_reached is not None:
            await self._on_limit_reached()

    @staticmethod
    def _close_stream(stream: _StreamProtocol) -> None:
        try:
            stream.stop()
        except Exception:
            logger.debug("Error stopping sounddevice stream", exc_info=True)
        try:
            stream.close()
        except Exception:
            logger.debug("Error closing sounddevice stream", exc_info=True)
