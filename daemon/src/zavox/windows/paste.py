"""Clipboard copy and Ctrl+V paste delivery for Windows."""

from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)

PASTE_SETTLE_SECONDS = 0.06
KEY_STEP_SECONDS = 0.015
SUBMIT_DELAY_SECONDS = 0.08


def deliver_transcript(
    text: str,
    *,
    auto_paste: bool = True,
    auto_submit: bool = False,
) -> bool:
    """Copy transcript to Windows clipboard and optionally send Ctrl+V (+ Enter)."""
    cleaned = text.strip()
    if not cleaned:
        return False

    import pyperclip

    pyperclip.copy(cleaned)
    if not auto_paste:
        return True

    from pynput import keyboard

    time.sleep(PASTE_SETTLE_SECONDS)
    controller = keyboard.Controller()
    controller.press(keyboard.Key.ctrl_l)
    time.sleep(KEY_STEP_SECONDS)
    controller.press("v")
    time.sleep(KEY_STEP_SECONDS)
    controller.release("v")
    time.sleep(KEY_STEP_SECONDS)
    controller.release(keyboard.Key.ctrl_l)

    if auto_submit:
        time.sleep(SUBMIT_DELAY_SECONDS)
        controller.press(keyboard.Key.enter)
        time.sleep(KEY_STEP_SECONDS)
        controller.release(keyboard.Key.enter)

    logger.info(
        "Delivered transcript (chars=%d, auto_submit=%s)",
        len(cleaned),
        auto_submit,
        extra={"operation": "win_paste"},
    )
    return True
