"""Local faster-whisper inference wrapper with CUDA fallback and Hinglish prompting."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Protocol

import numpy as np

from zavox.audio import SAMPLE_RATE_HZ
from zavox.languages_data import ENGLISH_NAMES

logger = logging.getLogger(__name__)

DEFAULT_BEAM_SIZE = 1
TRANSLATE_BEAM_SIZE = 2
VAD_MIN_SILENCE_MS = 300
TRANSLATE_INITIAL_PROMPT = (
    "Hinglish, Urdu, and technical AI-coding prompt in clear English: "
    "git commit, pull request, npm install, pytest, refactor, API, Docker, "
    "is function ko refactor kar do, yeh bug fix karo."
)

# High-pass pre-filter: removes low-frequency rumble (HVAC hum, desk thumps,
# wind) before inference so background noise stops consuming decode attention.
NOISE_FILTER_CUTOFF_HZ = 80.0

# Conservative blocklist of exact Whisper "echo" hallucinations that surface
# under silence or heavy noise. Matching is exact after normalization, so only
# these full phrases are dropped, never partial matches inside longer text.
HALLUCINATION_PHRASES: frozenset[str] = frozenset(
    {
        "thank you",
        "thanks for watching",
        "thank you for watching",
        "thank you for watching this video",
        "please subscribe",
        "subscribe to my channel",
        "see you next time",
        "see you in the next video",
        "подписывайтесь на канал",
        "до новых встреч",
        "مرحبا بكم",
        "شكرا للمشاهدة",
        "danke fürs zuschauen",
        "gracias por ver",
        "ご視聴ありがとうございました",
    }
)

_FALLBACK_CPU_THREADS = 4

FallbackCallback = Callable[[str, str], Awaitable[None]]


class TranscriptionError(RuntimeError):
    """Raised when model loading or speech-to-text inference fails."""


class _TranscriptSegment(Protocol):
    @property
    def text(self) -> str: ...


class _WhisperModelProtocol(Protocol):
    def transcribe(
        self,
        audio: np.ndarray,
        *,
        language: str | None = None,
        task: str = "transcribe",
        beam_size: int = 5,
        multilingual: bool = False,
        initial_prompt: str | None = None,
        vad_filter: bool = False,
        vad_parameters: dict[str, int] | None = None,
        condition_on_previous_text: bool = True,
    ) -> tuple[Iterable[_TranscriptSegment], object]: ...


def normalize_hallucination(text: str) -> str:
    """Lowercase and strip punctuation/whitespace so exact phrase matching is stable."""
    return re.sub(r"[^\w\s]", "", text.lower(), flags=re.UNICODE).strip()


def filter_hallucinations(parts: Iterable[str]) -> list[str]:
    """Drop transcript segments that exactly match known Whisper echo phrases."""
    kept: list[str] = []
    for part in parts:
        normalized = normalize_hallucination(part)
        if normalized and normalized in HALLUCINATION_PHRASES:
            logger.info(
                "Dropped hallucination echo segment",
                extra={"operation": "hallucination_filter"},
            )
            continue
        kept.append(part)
    return kept


def apply_noise_filter(
    audio: np.ndarray,
    sample_rate_hz: int = SAMPLE_RATE_HZ,
    cutoff_hz: float = NOISE_FILTER_CUTOFF_HZ,
) -> np.ndarray:
    """Attenuate energy below ``cutoff_hz`` (voice-band high-pass) via FFT gating.

    Zero-phase (FFT) filtering is appropriate here because chunks are processed
    offline rather than streamed sample-by-sample, and it avoids pulling in a
    scipy dependency for a single biquad. Speech fundamentals sit at ~85-255 Hz
    for male voices, so the default cutoff targets rumble, not voice.
    """
    if audio.size == 0:
        return audio
    spectrum = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(audio.size, d=1.0 / sample_rate_hz)
    gain = np.ones_like(freqs)
    below = freqs < cutoff_hz
    gain[below] = 0.0
    transition = (freqs >= cutoff_hz) & (freqs < cutoff_hz * 2)
    gain[transition] = (freqs[transition] - cutoff_hz) / cutoff_hz
    return np.fft.irfft(spectrum * gain, n=audio.size).astype(np.float32)


def resolve_cpu_threads(cpu_threads: int) -> int:
    """Map 0 (auto) to the available CPU count; clamp positive values as-is."""
    if cpu_threads > 0:
        return cpu_threads
    getaffinity = getattr(os, "sched_getaffinity", None)
    if callable(getaffinity):
        available = len(getaffinity(0))
    else:  # pragma: no cover - non-Linux fallback
        available = os.cpu_count() or _FALLBACK_CPU_THREADS
    return max(1, available)


def build_initial_prompt(
    effective_task: str,
    custom_vocabulary: tuple[str, ...],
    language: str = "auto",
) -> str | None:
    """Build initial_prompt combining spoken-language, Hinglish/coding, and vocabulary priors."""
    parts: list[str] = []
    if language not in ("auto", "en") and language in ENGLISH_NAMES:
        parts.append(f"Spoken language: {ENGLISH_NAMES[language]}.")
    if effective_task == "translate":
        parts.append(TRANSLATE_INITIAL_PROMPT)
    if custom_vocabulary:
        parts.append("Vocabulary: " + ", ".join(custom_vocabulary) + ".")
    return " ".join(parts) if parts else None


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        return False


class WhisperTranscriber:
    """Thread-safe async wrapper around faster-whisper's WhisperModel."""

    def __init__(
        self,
        model_size: str = "medium",
        language: str = "auto",
        task: str = "translate",
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        custom_vocabulary: tuple[str, ...] = (),
        noise_filter: bool = True,
        vad_min_silence_ms: int = VAD_MIN_SILENCE_MS,
        on_fallback: FallbackCallback | None = None,
    ) -> None:
        self._model_size = model_size
        self._language = language
        self._task = task
        self._device = device
        self._compute_type = compute_type
        self._cpu_threads = resolve_cpu_threads(cpu_threads)
        self._custom_vocabulary = custom_vocabulary
        self._noise_filter = noise_filter
        self._vad_min_silence_ms = vad_min_silence_ms
        self._on_fallback = on_fallback
        self._model: _WhisperModelProtocol | None = None
        self._lock = asyncio.Lock()

    @property
    def model_size(self) -> str:
        """Return currently configured Whisper model identifier."""
        return self._model_size

    @property
    def language(self) -> str:
        """Return currently configured language."""
        return self._language

    @property
    def task(self) -> str:
        """Return currently configured task ('transcribe' or 'translate')."""
        return self._task

    @property
    def device(self) -> str:
        """Return currently configured inference device ('cpu' or 'cuda')."""
        return self._device

    @property
    def cpu_threads(self) -> int:
        """Return resolved CPU thread count (auto-detect already applied)."""
        return self._cpu_threads

    async def configure(
        self,
        model_size: str,
        language: str,
        task: str,
        device: str = "cpu",
        compute_type: str = "int8",
        custom_vocabulary: tuple[str, ...] = (),
        noise_filter: bool = True,
        vad_min_silence_ms: int = VAD_MIN_SILENCE_MS,
    ) -> bool:
        """Update model/inference settings; return True if model reload is required."""
        async with self._lock:
            reload_needed = (
                model_size != self._model_size
                or device != self._device
                or compute_type != self._compute_type
            )
            self._model_size = model_size
            self._language = language
            self._task = task
            self._device = device
            self._compute_type = compute_type
            self._custom_vocabulary = custom_vocabulary
            self._noise_filter = noise_filter
            self._vad_min_silence_ms = vad_min_silence_ms
            if reload_needed:
                self._model = None
                logger.info(
                    "Model configuration updated to %s (%s/%s)",
                    model_size,
                    device,
                    compute_type,
                    extra={"operation": "model_reconfigure"},
                )
            return reload_needed

    async def ensure_loaded(self) -> None:
        """Load the configured WhisperModel if not already warm in memory."""
        async with self._lock:
            if self._model is not None:
                return
            await self._load_locked()

    async def transcribe(self, audio: np.ndarray, context_prefix: str = "") -> str:
        """Transcribe or translate 16 kHz float32 mono audio into cleaned text."""
        if audio.size == 0:
            return ""

        async with self._lock:
            if self._model is None:
                await self._load_locked()
            model = self._model
            if model is None:
                raise TranscriptionError("WhisperModel failed to initialize")

            if self._noise_filter:
                audio = apply_noise_filter(audio)

            is_english_only = self._model_size.endswith(".en")
            lang_arg = (
                "en"
                if is_english_only
                else (None if self._language == "auto" else self._language)
            )
            effective_task = "transcribe" if is_english_only else self._task
            prompt = build_initial_prompt(effective_task, self._custom_vocabulary, self._language)
            if context_prefix:
                prompt = f"{prompt or ''} {context_prefix[-160:]}".strip()

            started = time.monotonic()
            try:
                text = await asyncio.to_thread(
                    self._run_inference_sync,
                    model,
                    audio,
                    lang_arg,
                    effective_task,
                    False,
                    prompt,
                    self._vad_min_silence_ms,
                )
            except Exception as exc:
                raise TranscriptionError(f"Inference failed: {exc}") from exc

            elapsed = time.monotonic() - started
            logger.info(
                "Transcription complete (task=%s, elapsed=%.2fs, chars=%d)",
                effective_task,
                elapsed,
                len(text),
                extra={"operation": "transcribe"},
            )
            return text

    async def _load_locked(self) -> None:
        started = time.monotonic()
        target_device = self._device
        target_compute = self._compute_type

        if target_device == "cuda" and not _cuda_available():
            await self._handle_cuda_fallback("No CUDA device detected; falling back to CPU (int8)")
            target_device = "cpu"
            target_compute = "int8"

        try:
            self._model = await asyncio.to_thread(
                self._create_model_sync,
                self._model_size,
                target_device,
                target_compute,
                self._cpu_threads,
            )
        except Exception as exc:
            if target_device == "cuda":
                await self._handle_cuda_fallback(
                    f"CUDA model load failed ({exc}); falling back to CPU (int8)"
                )
                try:
                    self._model = await asyncio.to_thread(
                        self._create_model_sync,
                        self._model_size,
                        "cpu",
                        "int8",
                        self._cpu_threads,
                    )
                except Exception as cpu_exc:
                    raise TranscriptionError(
                        f"Failed to load model {self._model_size!r}: {cpu_exc}"
                    ) from cpu_exc
            else:
                raise TranscriptionError(
                    f"Failed to load model {self._model_size!r}: {exc}"
                ) from exc

        elapsed = time.monotonic() - started
        logger.info(
            "Loaded faster-whisper model %s (%s) in %.2fs",
            self._model_size,
            target_device,
            elapsed,
            extra={"operation": "model_load"},
        )

    async def _handle_cuda_fallback(self, reason: str) -> None:
        logger.warning(reason, extra={"operation": "cuda_fallback"})
        if self._on_fallback is not None:
            await self._on_fallback("cuda_fallback", reason)

    @staticmethod
    def _create_model_sync(
        model_size: str,
        device: str,
        compute_type: str,
        cpu_threads: int,
    ) -> _WhisperModelProtocol:
        from faster_whisper import WhisperModel

        model: _WhisperModelProtocol = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
            cpu_threads=cpu_threads,
        )
        return model

    @staticmethod
    def _run_inference_sync(
        model: _WhisperModelProtocol,
        audio: np.ndarray,
        language: str | None,
        task: str,
        multilingual: bool,
        initial_prompt: str | None,
        vad_min_silence_ms: int,
    ) -> str:
        beam = TRANSLATE_BEAM_SIZE if task == "translate" else DEFAULT_BEAM_SIZE
        segments, _info = model.transcribe(
            audio,
            language=language,
            task=task,
            beam_size=beam,
            multilingual=multilingual,
            initial_prompt=initial_prompt,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": vad_min_silence_ms},
            condition_on_previous_text=False,
        )
        raw_parts = [seg.text.strip() for seg in segments if seg.text.strip()]
        return " ".join(filter_hallucinations(raw_parts)).strip()
