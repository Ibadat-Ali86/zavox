"""In-memory 16 kHz mono PCM audio capture with pause-aware chunk streaming."""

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
BYTES_PER_SECOND = SAMPLE_RATE_HZ * CHANNELS * BYTES_PER_SAMPLE
INT16_SCALE = 32768.0
READ_CHUNK_BYTES = 4096
STOP_TIMEOUT_SECONDS = 2.0

MIN_CHUNK_SECONDS = 10.0
MAX_CHUNK_SECONDS = 20.0
MIN_CHUNK_BYTES = int(MIN_CHUNK_SECONDS * BYTES_PER_SECOND)
MAX_CHUNK_BYTES = int(MAX_CHUNK_SECONDS * BYTES_PER_SECOND)
SILENCE_WINDOW_BYTES = int(0.4 * BYTES_PER_SECOND)
SILENCE_RMS_THRESHOLD = 0.015

# Adaptive chunking: in noisy environments a fixed silence threshold either
# never flushes (ambient noise keeps RMS above the fixed floor) or misfires.
# The noise floor is estimated from the quietest windows of the current buffer
# and the threshold is that floor scaled by a margin. A dynamic-range guard
# falls back to the fixed threshold when the buffer is uniformly loud (no
# quiet reference exists, e.g. continuous speech), and an absolute speech
# ceiling caps the threshold as a final safety net.
NOISE_FLOOR_WINDOW_SECONDS = 0.2
NOISE_FLOOR_PERCENTILE = 20
TYPICAL_LEVEL_PERCENTILE = 80
DYNAMIC_RANGE_FACTOR = 3.0
ADAPTIVE_SILENCE_MULTIPLIER = 4.0
SPEECH_RMS_CEILING = 0.25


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
    return byte_count / float(BYTES_PER_SECOND)


def noise_profile(samples: np.ndarray) -> tuple[float, float]:
    """Return (noise floor, typical level) as window-RMS percentiles of a buffer.

    The floor is the ``NOISE_FLOOR_PERCENTILE``-th percentile of fixed-window
    RMS values (the quietest ~20% of the buffer); the typical level is the
    ``TYPICAL_LEVEL_PERCENTILE``-th percentile. Their ratio measures whether
    the buffer actually contains distinguishable quiet passages.
    """
    if samples.size == 0:
        return 0.0, 0.0
    window = int(NOISE_FLOOR_WINDOW_SECONDS * SAMPLE_RATE_HZ)
    if samples.size < window:
        whole = float(np.sqrt(np.mean(samples * samples)))
        return whole, whole
    n_windows = samples.size // window
    windows = samples[: n_windows * window].reshape(n_windows, window)
    window_rms = np.sqrt(np.mean(windows * windows, axis=1))
    floor = float(np.percentile(window_rms, NOISE_FLOOR_PERCENTILE))
    typical = float(np.percentile(window_rms, TYPICAL_LEVEL_PERCENTILE))
    return floor, typical


def adaptive_silence_threshold(samples: np.ndarray) -> float:
    """Return an RMS silence threshold scaled to the buffer's measured noise floor.

    Falls back to the fixed threshold when the buffer has no dynamic range
    (uniformly loud, e.g. continuous speech), so a loud room never tricks the
    flush logic into cutting a dictation mid-sentence.
    """
    floor, typical = noise_profile(samples)
    if typical < DYNAMIC_RANGE_FACTOR * floor:
        return SILENCE_RMS_THRESHOLD
    adaptive = max(SILENCE_RMS_THRESHOLD, floor * ADAPTIVE_SILENCE_MULTIPLIER)
    return min(adaptive, SPEECH_RMS_CEILING)


def is_trailing_silence(pcm_bytes: bytes, threshold: float | None = None) -> bool:
    """Return True if the trailing audio window is below the silence RMS threshold.

    With ``threshold=None`` the legacy fixed floor is used; callers doing
    adaptive chunking pass ``adaptive_silence_threshold(buffer)`` instead.
    """
    if len(pcm_bytes) < SILENCE_WINDOW_BYTES:
        return False
    tail = pcm16_to_float32(pcm_bytes[-SILENCE_WINDOW_BYTES:])
    if tail.size == 0:
        return False
    rms = float(np.sqrt(np.mean(tail * tail)))
    if threshold is None:
        threshold = SILENCE_RMS_THRESHOLD
    return rms < min(threshold, SPEECH_RMS_CEILING)


class AudioRecorder:
    """Captures microphone audio into memory and optionally streams chunks on pauses."""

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
        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._buffer = bytearray()
        self._total_bytes = 0
        self._lock = asyncio.Lock()

    @property
    def is_recording(self) -> bool:
        """Return True while an active capture subprocess is running."""
        return self._process is not None

    def set_max_duration(self, max_duration_seconds: float) -> None:
        """Update the maximum recording byte cap for subsequent captures."""
        self._max_bytes = int(max_duration_seconds * BYTES_PER_SECOND)

    async def start(self) -> None:
        """Start capturing microphone audio via parecord."""
        async with self._lock:
            if self._process is not None:
                return

            parecord_bin = shutil.which("parecord")
            if parecord_bin is None:
                raise AudioCaptureError("parecord executable not found in PATH")

            self._buffer = bytearray()
            self._total_bytes = 0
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
        """Stop capturing and return remaining float32 tail, or None if clip is too short."""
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
        total = self._total_bytes
        self._buffer = bytearray()
        self._total_bytes = 0

        duration = duration_seconds_for_bytes(total)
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
        self._total_bytes = 0

    async def _read_loop(self) -> None:
        proc = self._process
        if proc is None or proc.stdout is None:
            return

        limit_hit = False
        while True:
            chunk = await proc.stdout.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            remaining = self._max_bytes - self._total_bytes
            if remaining <= 0:
                limit_hit = True
                break
            accepted = chunk[:remaining]
            self._buffer.extend(accepted)
            self._total_bytes += len(accepted)

            await self._maybe_flush_chunk()
            if self._total_bytes >= self._max_bytes:
                limit_hit = True
                break

        if limit_hit and self._on_limit_reached is not None:
            logger.warning(
                "Maximum recording duration reached; auto-stopping",
                extra={"operation": "audio_cap"},
            )
            asyncio.create_task(self._invoke_limit_callback())

    async def _maybe_flush_chunk(self) -> None:
        if self._on_chunk is None:
            return
        buf_len = len(self._buffer)
        if buf_len < MIN_CHUNK_BYTES:
            return
        snapshot = bytes(self._buffer)
        samples = pcm16_to_float32(snapshot)
        should_flush = buf_len >= MAX_CHUNK_BYTES or is_trailing_silence(
            snapshot, threshold=adaptive_silence_threshold(samples)
        )
        if not should_flush:
            return
        self._buffer.clear()
        if samples.size > 0:
            await self._on_chunk(samples)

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
