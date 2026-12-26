"""Windows background app entrypoint with optional system tray icon."""

from __future__ import annotations

import asyncio
import logging
import signal
import threading
from pathlib import Path
from typing import Protocol

import numpy as np

from zavox.config import load_config, load_corrections
from zavox.controller import ZavoxController
from zavox.transcriber import WhisperTranscriber
from zavox.windows.audio import WindowsAudioRecorder
from zavox.windows.hotkey import WindowsHotkeyMonitor
from zavox.windows.paste import deliver_transcript

logger = logging.getLogger(__name__)


class _TrayIconProtocol(Protocol):
    icon: object
    title: str

    def run(self) -> None: ...

    def stop(self) -> None: ...


_STATE_COLORS: dict[str, tuple[int, int, int]] = {
    "idle": (34, 197, 94),
    "loading": (59, 130, 246),
    "listening": (239, 68, 68),
    "transcribing": (59, 130, 246),
    "error": (245, 158, 11),
}


def _make_tray_image(state: str) -> object:
    from PIL import Image, ImageDraw

    size = 64
    color = _STATE_COLORS.get(state, (148, 163, 184))
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((6, 6, size - 6, size - 6), fill=(24, 24, 28, 255), outline=color, width=5)
    draw.ellipse((22, 22, size - 22, size - 22), fill=color)
    return img


def _start_tray_icon(
    controller: ZavoxController,
    loop: asyncio.AbstractEventLoop,
    stop_event: asyncio.Event,
    auto_paste_flag: list[bool],
    auto_submit_flag: list[bool],
) -> _TrayIconProtocol | None:
    try:
        import pystray
    except ImportError:
        logger.warning("pystray not installed; running Windows daemon headless")
        return None

    def on_toggle_listen(_icon: _TrayIconProtocol, _item: object) -> None:
        coro = (
            controller.stop_recording()
            if controller.state == "listening"
            else controller.start_recording()
        )
        asyncio.run_coroutine_threadsafe(coro, loop)

    def on_toggle_paste(_icon: _TrayIconProtocol, _item: object) -> None:
        auto_paste_flag[0] = not auto_paste_flag[0]

    def on_toggle_submit(_icon: _TrayIconProtocol, _item: object) -> None:
        auto_submit_flag[0] = not auto_submit_flag[0]

    def on_quit(icon: _TrayIconProtocol, _item: object) -> None:
        loop.call_soon_threadsafe(stop_event.set)
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(
            lambda _item: f"Zavox — {controller.state.title()} ({controller.config.model_size})",
            None,
            enabled=False,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Start / Stop Listening", on_toggle_listen),
        pystray.MenuItem(
            "Auto-paste on release",
            on_toggle_paste,
            checked=lambda _item: auto_paste_flag[0],
        ),
        pystray.MenuItem(
            "Auto-press Enter after paste",
            on_toggle_submit,
            checked=lambda _item: auto_submit_flag[0],
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Zavox", on_quit),
    )
    icon: _TrayIconProtocol = pystray.Icon("zavox", _make_tray_image("idle"), "Zavox", menu)
    thread = threading.Thread(target=icon.run, name="zavox-tray", daemon=True)
    thread.start()
    return icon


async def run_windows_app(
    config_path: Path | None,
    corrections_path: Path | None,
    prewarm: bool,
) -> None:
    """Run Zavox on Windows with global pynput hotkey, sounddevice, and tray icon."""
    config = load_config(config_path)
    corrections = load_corrections(corrections_path)
    auto_paste_flag = [True]
    auto_submit_flag = [False]
    tray_holder: list[_TrayIconProtocol | None] = []
    controller_holder: list[ZavoxController] = []

    async def on_state(state: str, _detail: str) -> None:
        if tray_holder and tray_holder[0] is not None:
            try:
                tray_holder[0].icon = _make_tray_image(state)
                tray_holder[0].title = f"Zavox — {state.title()}"
            except Exception:
                logger.debug("Tray icon update skipped", exc_info=True)

    async def on_transcript(text: str) -> None:
        await asyncio.to_thread(
            deliver_transcript,
            text,
            auto_paste=auto_paste_flag[0],
            auto_submit=auto_submit_flag[0],
        )

    async def on_error(code: str, msg: str) -> None:
        logger.error("Zavox error [%s]: %s", code, msg, extra={"operation": "win_error"})

    async def on_audio_cap() -> None:
        if controller_holder:
            await controller_holder[0].stop_recording()

    async def on_audio_chunk(chunk: object) -> None:
        if controller_holder and isinstance(chunk, np.ndarray):
            await controller_holder[0].enqueue_audio_chunk(chunk)

    recorder = WindowsAudioRecorder(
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
    )
    controller_holder.append(controller)

    monitor = WindowsHotkeyMonitor(
        key_name=config.hotkey,
        on_press=controller.start_recording,
        on_release=controller.stop_recording,
        activation_mode=config.activation_mode,
        is_recording=lambda: recorder.is_recording,
    )
    controller.attach_hotkey_monitor(monitor)
    await monitor.start()

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    tray = _start_tray_icon(controller, loop, stop_event, auto_paste_flag, auto_submit_flag)
    tray_holder.append(tray)

    if prewarm:
        asyncio.create_task(controller.prewarm())

    def _handle_sigint(_sig: int, _frame: object) -> None:
        loop.call_soon_threadsafe(stop_event.set)

    signal.signal(signal.SIGINT, _handle_sigint)
    logger.info(
        "Zavox Windows ready (hotkey=%s, mode=%s, model=%s)",
        config.hotkey,
        config.activation_mode,
        config.model_size,
        extra={"operation": "win_ready"},
    )

    try:
        await stop_event.wait()
    finally:
        logger.info("Shutting down Zavox Windows", extra={"operation": "shutdown"})
        await controller.cancel_recording()
        await monitor.stop()
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                logger.debug("Tray icon stop skipped", exc_info=True)
