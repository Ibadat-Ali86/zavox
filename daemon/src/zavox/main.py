"""CLI entrypoint and daemon lifecycle management for Zavox (Linux & Windows)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from zavox.logging_setup import configure_logging

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse daemon CLI flags."""
    parser = argparse.ArgumentParser(description="Zavox local faster-whisper dictation daemon")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional path to JSON configuration file",
    )
    parser.add_argument(
        "--corrections",
        type=Path,
        default=None,
        help="Optional path to word corrections JSON file",
    )
    parser.add_argument(
        "--prewarm",
        action="store_true",
        help="Load the Whisper model into memory on startup",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args(argv)


async def run_daemon(
    config_path: Path | None,
    corrections_path: Path | None,
    prewarm: bool,
) -> None:
    """Run Linux D-Bus + evdev daemon until SIGINT or SIGTERM."""
    from dbus_fast.aio import MessageBus

    from zavox.audio import AudioRecorder
    from zavox.config import load_config, load_corrections
    from zavox.controller import ZavoxController
    from zavox.dbus_service import DBUS_NAME, DBUS_PATH, ZavoxDBusInterface
    from zavox.hotkey import HotkeyMonitor
    from zavox.protocols import HotkeyError
    from zavox.transcriber import WhisperTranscriber

    config = load_config(config_path)
    corrections = load_corrections(corrections_path)
    bus = await MessageBus().connect()

    controller_holder: list[ZavoxController] = []
    iface_holder: list[ZavoxDBusInterface] = []

    async def on_state(state: str, detail: str) -> None:
        if iface_holder:
            iface_holder[0].StateChanged(state, detail)

    async def on_transcript(text: str) -> None:
        if iface_holder:
            iface_holder[0].TranscriptReady(text)

    async def on_partial_transcript(text: str) -> None:
        if iface_holder:
            iface_holder[0].PartialTranscript(text)

    async def on_error(code: str, msg: str) -> None:
        if iface_holder:
            iface_holder[0].ErrorOccurred(code, msg)

    async def on_audio_cap() -> None:
        if controller_holder:
            await controller_holder[0].stop_recording()

    async def on_audio_chunk(chunk: object) -> None:
        if controller_holder:
            import numpy as np

            if isinstance(chunk, np.ndarray):
                await controller_holder[0].enqueue_audio_chunk(chunk)

    recorder = AudioRecorder(
        max_duration_seconds=config.max_recording_seconds,
        min_duration_seconds=config.min_recording_seconds,
        on_limit_reached=on_audio_cap,
        on_chunk=on_audio_chunk,
    )
    transcriber = WhisperTranscriber(
        model_size=config.model_size,
        language=config.language,
        task=config.task,
        device=config.device,
        compute_type=config.compute_type,
        cpu_threads=config.cpu_threads,
        custom_vocabulary=config.custom_vocabulary,
        noise_filter=config.noise_filter,
        vad_min_silence_ms=config.vad_min_silence_ms,
        on_fallback=on_error,
    )
    controller = ZavoxController(
        config=config,
        recorder=recorder,
        transcriber=transcriber,
        corrections=corrections,
        config_path=config_path,
        corrections_path=corrections_path,
        on_state_changed=on_state,
        on_transcript_ready=on_transcript,
        on_error=on_error,
        on_partial_transcript=on_partial_transcript,
    )
    controller_holder.append(controller)

    iface = ZavoxDBusInterface(controller)
    iface_holder.append(iface)

    bus.export(DBUS_PATH, iface)
    await bus.request_name(DBUS_NAME)
    logger.info("Registered D-Bus service %s", DBUS_NAME, extra={"operation": "dbus_ready"})

    monitor = HotkeyMonitor(
        key_name=config.hotkey,
        on_press=controller.start_recording,
        on_release=controller.stop_recording,
        activation_mode=config.activation_mode,
        is_recording=lambda: recorder.is_recording,
    )
    controller.attach_hotkey_monitor(monitor)

    try:
        await monitor.start()
    except HotkeyError as exc:
        logger.error("Hotkey monitor inactive: %s", exc, extra={"operation": "hotkey_init"})
        iface.ErrorOccurred("hotkey_error", str(exc))

    if prewarm:
        asyncio.create_task(controller.prewarm())

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    try:
        await stop_event.wait()
    finally:
        logger.info("Shutting down zavox daemon", extra={"operation": "shutdown"})
        await controller.cancel_recording()
        await monitor.stop()
        bus.disconnect()


def cli_entrypoint(argv: list[str] | None = None) -> None:
    """Synchronous console script entrypoint dispatching by OS platform."""
    args = parse_args(argv)
    configure_logging(logging.DEBUG if args.verbose else logging.INFO)
    if sys.platform == "win32":
        from zavox.windows.app import run_windows_app

        asyncio.run(
            run_windows_app(
                config_path=args.config,
                corrections_path=args.corrections,
                prewarm=args.prewarm,
            )
        )
        return

    asyncio.run(
        run_daemon(
            config_path=args.config,
            corrections_path=args.corrections,
            prewarm=args.prewarm,
        )
    )
