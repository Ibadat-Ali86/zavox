"""In-memory 16 kHz mono PCM audio capture via parecord."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
from collections.abc import Awaitable, Callable

import numpy as np

logger = logging.getLogger(__name__)

SAMPLE_RATE_HZ = 16_000
CHANNELS = 1
BYTES_PER_SAMPLE = 2
INT16_SCALE = 32768.0
READ_CHUNK_BYTES = 4096
STOP_TIMEOUT_SECONDS = 2.0


class AudioCaptureError(RuntimeError):
    """Raised when audio capture cannot start or fails unexpectedly."""


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    """Convert raw s16le PCM bytes to normalized [-1.0, 1.0] float32 mono samples."""
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % BYTES_PER_SAMPLE)
    if usable_len <= 0:
        return np.empty(0, dtype=np.float32)
    samples = np.frombuffer(pcm_bytes[:usable_len], dtype=np.int16)
    return (samples.astype(np.float32) / INT16_SCALE).copy()


def duration_seconds_for_bytes(byte_count: int) -> float:
    """Return recording duration in seconds for raw 16 kHz s16le mono bytes."""
    bytes_per_second = SAMPLE_RATE_HZ * CHANNELS * BYTES_PER_SAMPLE
    return byte_count / float(bytes_per_second)


class AudioRecorder:
    """Captures microphone audio into memory without writing audio files to disk."""

    def __init__(
        self,
        max_duration_seconds: float = 120.0,
        min_duration_seconds: float = 0.25,
        on_limit_reached: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self._max_bytes = int(max_duration_seconds * SAMPLE_RATE_HZ * CHANNELS * BYTES_PER_SAMPLE)
        self._min_duration_seconds = min_duration_seconds
        self._on_limit_reached = on_limit_reached
        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._buffer = bytearray()
        self._lock = asyncio.Lock()

    @property
    def is_recording(self) -> bool:
        """Return True while an active capture subprocess is running."""
        return self._process is not None

    def set_max_duration(self, max_duration_seconds: float) -> None:
        """Update the maximum recording byte cap for subsequent captures."""
        self._max_bytes = int(max_duration_seconds * SAMPLE_RATE_HZ * CHANNELS * BYTES_PER_SAMPLE)

    async def start(self) -> None:
        """Start capturing microphone audio via parecord."""
        async with self._lock:
            if self._process is not None:
                return

            parecord_bin = shutil.which("parecord")
            if parecord_bin is None:
                raise AudioCaptureError("parecord executable not found in PATH")

            self._buffer = bytearray()
            self._process = await asyncio.create_subprocess_exec(
                parecord_bin,
                "--raw",
                f"--rate={SAMPLE_RATE_HZ}",
                f"--channels={CHANNELS}",
                "--format=s16le",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._reader_task = asyncio.create_task(self._read_loop())
            logger.info("Audio capture started", extra={"operation": "audio_start"})

    async def stop(self) -> np.ndarray | None:
        """Stop capturing and return float32 samples, or None if clip is too short."""
        async with self._lock:
            proc = self._process
            reader = self._reader_task
            self._process = None
            self._reader_task = None

        if proc is None:
            return None

        await self._terminate_process(proc)
        if reader is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await reader

        raw = bytes(self._buffer)
        self._buffer = bytearray()

        duration = duration_seconds_for_bytes(len(raw))
        logger.info(
            "Audio capture stopped (duration=%.2fs)",
            duration,
            extra={"operation": "audio_stop"},
        )
        if duration < self._min_duration_seconds:
            return None

        return pcm16_to_float32(raw)

    async def cancel(self) -> None:
        """Abort capture immediately and discard any buffered audio."""
        async with self._lock:
            proc = self._process
            reader = self._reader_task
            self._process = None
            self._reader_task = None

        if proc is not None:
            await self._terminate_process(proc)
        if reader is not None:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader
        self._buffer = bytearray()

    async def _read_loop(self) -> None:
        proc = self._process
        if proc is None or proc.stdout is None:
            return

        limit_hit = False
        while True:
            chunk = await proc.stdout.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            remaining = self._max_bytes - len(self._buffer)
            if remaining <= 0:
                limit_hit = True
                break
            self._buffer.extend(chunk[:remaining])
            if len(self._buffer) >= self._max_bytes:
                limit_hit = True
                break

        if limit_hit and self._on_limit_reached is not None:
            logger.warning(
                "Maximum recording duration reached; auto-stopping",
                extra={"operation": "audio_cap"},
            )
            asyncio.create_task(self._invoke_limit_callback())

    async def _invoke_limit_callback(self) -> None:
        if self._on_limit_reached is not None:
            await self._on_limit_reached()

    async def _terminate_process(self, proc: asyncio.subprocess.Process) -> None:
        if proc.returncode is not None:
            return
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=STOP_TIMEOUT_SECONDS)
        except TimeoutError:
            proc.kill()
            await proc.wait()
