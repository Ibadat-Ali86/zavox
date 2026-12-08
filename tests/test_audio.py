"""Unit tests for audio PCM conversion, limits, and AudioRecorder lifecycle."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import numpy as np

from zavox.audio import (
    SILENCE_WINDOW_BYTES,
    AudioCaptureError,
    AudioRecorder,
    duration_seconds_for_bytes,
    is_trailing_silence,
    pcm16_to_float32,
)


def test_is_trailing_silence_distinguishes_silence_and_speech() -> None:
    silent = bytes(SILENCE_WINDOW_BYTES)
    assert is_trailing_silence(silent) is True
    loud = np.full(SILENCE_WINDOW_BYTES // 2, 10_000, dtype=np.int16).tobytes()
    assert is_trailing_silence(loud) is False
    assert is_trailing_silence(b"\x00\x00" * 10) is False


def test_pcm16_to_float32_normalizes_and_handles_odd_bytes() -> None:
    samples = np.array([0, 32767, -32768], dtype=np.int16)
    raw = samples.tobytes() + b"\x7f"
    converted = pcm16_to_float32(raw)
    assert converted.dtype == np.float32
    assert len(converted) == 3
    assert np.isclose(converted[0], 0.0)
    assert np.isclose(converted[1], 32767.0 / 32768.0)
    assert np.isclose(converted[2], -1.0)


def test_pcm16_to_float32_empty() -> None:
    assert pcm16_to_float32(b"").size == 0
    assert pcm16_to_float32(b"\x01").size == 0


def test_duration_seconds_for_bytes() -> None:
    assert duration_seconds_for_bytes(32_000) == 1.0
    assert duration_seconds_for_bytes(8_000) == 0.25


def test_set_max_duration_updates_byte_cap() -> None:
    recorder = AudioRecorder(max_duration_seconds=120.0)
    assert recorder._max_bytes == 120 * 32_000
    recorder.set_max_duration(300.0)
    assert recorder._max_bytes == 300 * 32_000


async def test_audio_recorder_missing_parecord_raises() -> None:
    recorder = AudioRecorder()
    with patch("shutil.which", return_value=None):
        try:
            await recorder.start()
            raise AssertionError("Expected AudioCaptureError")
        except AudioCaptureError as exc:
            assert "parecord" in str(exc)


async def test_audio_recorder_short_clip_returns_none() -> None:
    class FakeStdout:
        def __init__(self, chunks: list[bytes]) -> None:
            self._chunks = chunks

        async def read(self, _n: int) -> bytes:
            return self._chunks.pop(0) if self._chunks else b""

    class FakeProc:
        def __init__(self) -> None:
            self.stdout = FakeStdout([b"\x00\x01" * 100])
            self.returncode: int | None = None

        def terminate(self) -> None:
            self.returncode = 0

        def kill(self) -> None:
            self.returncode = -9

        async def wait(self) -> int:
            return 0

    recorder = AudioRecorder(min_duration_seconds=0.25)
    with (
        patch("shutil.which", return_value="/usr/bin/parecord"),
        patch("asyncio.create_subprocess_exec", AsyncMock(return_value=FakeProc())),
    ):
        await recorder.start()
        await asyncio.sleep(0.01)
        result = await recorder.stop()
        assert result is None


async def test_audio_recorder_valid_clip_returns_float32() -> None:
    pcm = np.full(8000, 16384, dtype=np.int16).tobytes()

    class FakeStdout:
        def __init__(self, payload: bytes) -> None:
            self._sent = False
            self._payload = payload

        async def read(self, _n: int) -> bytes:
            if self._sent:
                return b""
            self._sent = True
            return self._payload

    class FakeProc:
        def __init__(self) -> None:
            self.stdout = FakeStdout(pcm)
            self.returncode: int | None = None

        def terminate(self) -> None:
            self.returncode = 0

        def kill(self) -> None:
            self.returncode = -9

        async def wait(self) -> int:
            return 0

    recorder = AudioRecorder(min_duration_seconds=0.25)
    with (
        patch("shutil.which", return_value="/usr/bin/parecord"),
        patch("asyncio.create_subprocess_exec", AsyncMock(return_value=FakeProc())),
    ):
        await recorder.start()
        await asyncio.sleep(0.01)
        result = await recorder.stop()
        assert result is not None
        assert result.dtype == np.float32
        assert len(result) == 8000
        assert np.allclose(result, 0.5)
