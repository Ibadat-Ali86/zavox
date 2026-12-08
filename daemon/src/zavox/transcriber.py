"""Local faster-whisper inference wrapper with CUDA fallback and Hinglish prompting."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Protocol

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_BEAM_SIZE = 1
TRANSLATE_BEAM_SIZE = 2
VAD_MIN_SILENCE_MS = 300
TRANSLATE_INITIAL_PROMPT = (
    "Hinglish, Urdu, and technical AI-coding prompt in clear English: "
    "git commit, pull request, npm install, pytest, refactor, API, Docker, "
    "is function ko refactor kar do, yeh bug fix karo."
)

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


def build_initial_prompt(
    effective_task: str,
    custom_vocabulary: tuple[str, ...],
) -> str | None:
    """Build initial_prompt combining Hinglish/coding priors with user vocabulary."""
    parts: list[str] = []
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
        on_fallback: FallbackCallback | None = None,
    ) -> None:
        self._model_size = model_size
        self._language = language
        self._task = task
        self._device = device
        self._compute_type = compute_type
        self._cpu_threads = cpu_threads
        self._custom_vocabulary = custom_vocabulary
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

    async def configure(
        self,
        model_size: str,
        language: str,
        task: str,
        device: str = "cpu",
        compute_type: str = "int8",
        custom_vocabulary: tuple[str, ...] = (),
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

            is_english_only = self._model_size.endswith(".en")
            lang_arg = (
                "en"
                if is_english_only
                else (None if self._language == "auto" else self._language)
            )
            effective_task = "transcribe" if is_english_only else self._task
            prompt = build_initial_prompt(effective_task, self._custom_vocabulary)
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
            vad_parameters={"min_silence_duration_ms": VAD_MIN_SILENCE_MS},
            condition_on_previous_text=False,
        )
        parts = [seg.text.strip() for seg in segments if seg.text.strip()]
        return " ".join(parts).strip()
