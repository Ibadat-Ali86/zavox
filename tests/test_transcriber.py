"""Unit tests for WhisperTranscriber translation, vocabulary hinting, and CUDA fallback."""

from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import patch

import numpy as np

from zavox.audio import SAMPLE_RATE_HZ
from zavox.transcriber import (
    TRANSLATE_BEAM_SIZE,
    WhisperTranscriber,
    apply_noise_filter,
    build_initial_prompt,
    filter_hallucinations,
    resolve_cpu_threads,
)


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


def _sine_rms(freq_hz: float, seconds: float = 1.0) -> float:
    t = np.arange(int(SAMPLE_RATE_HZ * seconds), dtype=np.float32) / SAMPLE_RATE_HZ
    return float(np.sqrt(np.mean(apply_noise_filter(0.5 * np.sin(2 * np.pi * freq_hz * t)) ** 2)))


# RMS of an unfiltered 0.5-amplitude sine is amplitude / sqrt(2).
UNFILTERED_SINE_RMS = 0.5 / 2**0.5


def test_noise_filter_attenuates_rumble_but_keeps_voice_band() -> None:
    rumble = _sine_rms(50.0)
    assert rumble < 0.05 * UNFILTERED_SINE_RMS  # ≥95% of sub-80 Hz rumble removed

    voice = _sine_rms(220.0)
    assert voice > 0.9 * UNFILTERED_SINE_RMS  # voice-band fundamentals largely preserved


def test_filter_hallucinations_drops_exact_echo_phrases_only() -> None:
    assert filter_hallucinations(["Thank you."]) == []
    assert filter_hallucinations(["Thanks for watching!"]) == []
    assert filter_hallucinations(["Подписывайтесь на канал."]) == []
    assert filter_hallucinations(["Thank you for watching this video"]) == []
    assert filter_hallucinations(["Thank you for watching this video with my friend"]) == [
        "Thank you for watching this video with my friend"
    ]
    assert filter_hallucinations(["Thank you.", "deploy zavoks now"]) == ["deploy zavoks now"]
    assert filter_hallucinations([]) == []


def test_build_initial_prompt_includes_spoken_language_bias() -> None:
    assert build_initial_prompt("translate", (), "auto") is not None
    prompt_ar = build_initial_prompt("translate", (), "ar")
    assert prompt_ar is not None and prompt_ar.startswith("Spoken language: Arabic.")
    prompt_bn = build_initial_prompt("transcribe", ("FastAPI",), "bn")
    assert prompt_bn is not None
    assert prompt_bn.startswith("Spoken language: Bengali.")
    assert "FastAPI" in prompt_bn
    assert "Hinglish" not in prompt_bn  # transcribe task: no translate prompt
    assert build_initial_prompt("transcribe", (), "auto") is None


def test_resolve_cpu_threads_auto_and_explicit() -> None:
    assert resolve_cpu_threads(7) == 7
    auto = resolve_cpu_threads(0)
    assert 1 <= auto <= 64
