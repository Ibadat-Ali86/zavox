"""Unit tests for WhisperTranscriber translation, vocabulary hinting, and CUDA fallback."""

from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import patch

import numpy as np

from zavox.transcriber import TRANSLATE_BEAM_SIZE, WhisperTranscriber


@dataclass
class _FakeSegment:
    text: str


class _FakeModel:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def transcribe(self, audio: np.ndarray, **kwargs: object) -> tuple[list[_FakeSegment], object]:
        self.calls.append({"len": len(audio), **kwargs})
        return ([_FakeSegment(" Hello "), _FakeSegment("world! ")], object())


async def test_transcriber_translates_with_beam5_and_vocabulary() -> None:
    fake_model = _FakeModel()
    transcriber = WhisperTranscriber(
        model_size="medium",
        language="auto",
        task="translate",
        cpu_threads=4,
        custom_vocabulary=("Zavox", "FastAPI"),
    )

    with patch.object(WhisperTranscriber, "_create_model_sync", return_value=fake_model) as loader:
        audio = np.ones(1600, dtype=np.float32) * 0.1
        text = await transcriber.transcribe(audio, context_prefix="previous sentence")
        assert text == "Hello world!"
        loader.assert_called_once_with("medium", "cpu", "int8", 4)
        assert fake_model.calls[0]["language"] is None
        assert fake_model.calls[0]["task"] == "translate"
        assert fake_model.calls[0]["beam_size"] == TRANSLATE_BEAM_SIZE
        assert fake_model.calls[0]["multilingual"] is False
        assert "Zavox, FastAPI" in str(fake_model.calls[0]["initial_prompt"])
        assert "previous sentence" in str(fake_model.calls[0]["initial_prompt"])

        assert await transcriber.transcribe(np.empty(0, dtype=np.float32)) == ""

        reload_needed = await transcriber.configure("tiny.en", "ur", "translate")
        assert reload_needed is True
        await transcriber.transcribe(audio)
        assert fake_model.calls[1]["language"] == "en"
        assert fake_model.calls[1]["task"] == "transcribe"
        assert fake_model.calls[1]["beam_size"] == 1


async def test_transcriber_falls_back_to_cpu_when_cuda_unavailable() -> None:
    fake_model = _FakeModel()
    fallbacks: list[tuple[str, str]] = []

    async def on_fallback(code: str, msg: str) -> None:
        fallbacks.append((code, msg))

    transcriber = WhisperTranscriber(
        model_size="small",
        device="cuda",
        compute_type="float16",
        on_fallback=on_fallback,
    )

    with (
        patch("zavox.transcriber._cuda_available", return_value=False),
        patch.object(WhisperTranscriber, "_create_model_sync", return_value=fake_model) as loader,
    ):
        await transcriber.ensure_loaded()
        loader.assert_called_once_with("small", "cpu", "int8", 4)
        assert fallbacks and fallbacks[0][0] == "cuda_fallback"
