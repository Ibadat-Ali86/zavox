"""Integration and state-machine tests for ZavoxController."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest

from zavox.audio import AudioCaptureError
from zavox.config import ConfigError, DaemonConfig
from zavox.controller import ZavoxController
from zavox.transcriber import TranscriptionError


def _make_controller(
    tmp_path: Path,
    *,
    audio_return: np.ndarray | None = None,
    transcript: str = "hello agent",
    corrections: dict[str, str] | None = None,
) -> tuple[ZavoxController, list[tuple[str, str]], list[str], list[tuple[str, str]], list[str]]:
    states: list[tuple[str, str]] = []
    transcripts: list[str] = []
    errors: list[tuple[str, str]] = []
    partials: list[str] = []

    recorder = MagicMock()
    recorder.start = AsyncMock()
    recorder.stop = AsyncMock(return_value=audio_return)
    recorder.cancel = AsyncMock()
    recorder.set_max_duration = MagicMock()

    transcriber = MagicMock()
    transcriber.transcribe = AsyncMock(return_value=transcript)
    transcriber.configure = AsyncMock(return_value=False)
    transcriber.ensure_loaded = AsyncMock()

    async def on_state(s: str, d: str) -> None:
        states.append((s, d))

    async def on_tx(t: str) -> None:
        transcripts.append(t)

    async def on_err(c: str, m: str) -> None:
        errors.append((c, m))

    async def on_partial(t: str) -> None:
        partials.append(t)

    ctrl = ZavoxController(
        config=DaemonConfig(),
        recorder=recorder,
        transcriber=transcriber,
        corrections=corrections,
        config_path=tmp_path / "config.json",
        corrections_path=tmp_path / "corrections.json",
        on_state_changed=on_state,
        on_transcript_ready=on_tx,
        on_error=on_err,
        on_partial_transcript=on_partial,
    )
    return ctrl, states, transcripts, errors, partials


async def test_controller_happy_path_and_corrections(tmp_path: Path) -> None:
    audio = np.ones(4000, dtype=np.float32)
    ctrl, states, transcripts, errors, _partials = _make_controller(
        tmp_path,
        audio_return=audio,
        transcript="deploy zavoks fix",
        corrections={"zavoks": "Zavox"},
    )

    assert await ctrl.start_recording() is True
    assert ctrl.state == "listening"
    assert await ctrl.start_recording() is False

    assert await ctrl.stop_recording() is True
    assert ctrl.state == "idle"
    assert transcripts == ["deploy Zavox fix"]
    assert errors == []
    assert [s[0] for s in states] == ["listening", "transcribing", "idle"]


async def test_controller_short_clip_skips_transcription(tmp_path: Path) -> None:
    ctrl, states, transcripts, errors, _partials = _make_controller(tmp_path, audio_return=None)
    assert await ctrl.start_recording() is True
    assert await ctrl.stop_recording() is False
    assert transcripts == []
    assert errors == []
    assert [s[0] for s in states] == ["listening", "idle"]


async def test_controller_handles_audio_and_transcription_errors(tmp_path: Path) -> None:
    audio = np.ones(4000, dtype=np.float32)
    ctrl, _states, transcripts, errors, _partials = _make_controller(tmp_path, audio_return=audio)

    ctrl._recorder.start = AsyncMock(side_effect=AudioCaptureError("no mic"))
    assert await ctrl.start_recording() is False
    assert ctrl.state == "idle"
    assert errors[-1][0] == "audio_error"

    ctrl._recorder.start = AsyncMock()
    ctrl._transcriber.transcribe = AsyncMock(side_effect=TranscriptionError("oom"))
    assert await ctrl.start_recording() is True
    assert await ctrl.stop_recording() is False
    assert ctrl.state == "idle"
    assert transcripts == []
    assert errors[-1][0] == "transcription_error"


async def test_controller_updates_max_duration_and_rejects_invalid_model(tmp_path: Path) -> None:
    ctrl, _states, _tx, _err, _partials = _make_controller(tmp_path)
    assert await ctrl.update_config(
        model_size="small",
        hotkey="KEY_RIGHTALT",
        language="ur",
        task="translate",
        max_recording_seconds=300.0,
        activation_mode="toggle",
        custom_vocabulary=["Zavox"],
        corrections={"zavoks": "Zavox"},
    ) is True
    ctrl._recorder.set_max_duration.assert_called_with(300.0)
    assert ctrl.corrections == {"zavoks": "Zavox"}

    with pytest.raises(ConfigError):
        await ctrl.update_config("invalid-model", "KEY_RIGHTALT", "en")


async def test_controller_streams_and_joins_multiple_chunks(tmp_path: Path) -> None:
    tail = np.ones(1600, dtype=np.float32)
    ctrl, _states, transcripts, errors, partials = _make_controller(tmp_path, audio_return=tail)
    ctrl._transcriber.transcribe = AsyncMock(side_effect=["First part.", "Second part."])

    assert await ctrl.start_recording() is True
    await ctrl.enqueue_audio_chunk(np.ones(3200, dtype=np.float32))
    assert await ctrl.stop_recording() is True

    assert errors == []
    # Partials fire for every worker chunk including the released tail; the
    # final join still delivers one consolidated transcript.
    assert partials == ["First part.", "Second part."]
    assert transcripts == ["First part. Second part."]
    assert ctrl._transcriber.transcribe.call_count == 2
    assert ctrl._transcriber.transcribe.call_args_list[1].kwargs["context_prefix"] == "First part."


async def test_controller_delivers_partial_transcript_on_chunk_error(tmp_path: Path) -> None:
    tail = np.ones(1600, dtype=np.float32)
    ctrl, _states, transcripts, errors, partials = _make_controller(tmp_path, audio_return=tail)
    ctrl._transcriber.transcribe = AsyncMock(
        side_effect=[TranscriptionError("oom"), "Second part."]
    )

    assert await ctrl.start_recording() is True
    await ctrl.enqueue_audio_chunk(np.ones(3200, dtype=np.float32))
    assert await ctrl.stop_recording() is True

    assert transcripts == ["Second part."]
    assert partials == ["Second part."]
    assert errors == [("partial_transcription", "oom")]
    assert ctrl.state == "idle"
