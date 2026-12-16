"""Contract and live session-bus RPC tests for ZavoxDBusInterface."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from dbus_fast import DBusError
from dbus_fast.aio import MessageBus

from zavox.config import DaemonConfig
from zavox.controller import ZavoxController
from zavox.dbus_service import DBUS_IFACE, DBUS_PATH, ZavoxDBusInterface


def _make_iface(tmp_path: Path) -> ZavoxDBusInterface:
    recorder = MagicMock()
    recorder.start = AsyncMock()
    recorder.stop = AsyncMock(return_value=None)
    recorder.cancel = AsyncMock()
    recorder.set_max_duration = MagicMock()

    transcriber = MagicMock()
    transcriber.configure = AsyncMock(return_value=False)

    ctrl = ZavoxController(
        config=DaemonConfig(),
        recorder=recorder,
        transcriber=transcriber,
        config_path=tmp_path / "config.json",
        corrections_path=tmp_path / "corrections.json",
    )
    return ZavoxDBusInterface(ctrl)


async def test_dbus_interface_rpc_roundtrip(tmp_path: Path) -> None:
    iface = _make_iface(tmp_path)
    xml = iface.introspect().to_xml()
    assert xml.attrib["name"] == DBUS_IFACE
    xml_text = ElementTree.tostring(xml, encoding="unicode")
    assert "PartialTranscript" in xml_text

    bus_name = f"com.github.ibadatali86.ZavoxTest_{os.getpid()}"
    server_bus = await MessageBus().connect()
    client_bus = await MessageBus().connect()
    try:
        server_bus.export(DBUS_PATH, iface)
        await server_bus.request_name(bus_name)

        introspection = await client_bus.introspect(bus_name, DBUS_PATH)
        proxy = client_bus.get_proxy_object(bus_name, DBUS_PATH, introspection)
        remote = proxy.get_interface(DBUS_IFACE)

        assert await remote.call_get_status() == ["idle", "small", "KEY_RIGHTALT", ""]  # type: ignore[attr-defined]
        assert await remote.call_set_config(  # type: ignore[attr-defined]
            "small",
            "KEY_F9",
            "ur",
            "translate",
            300.0,
            "toggle",
            "cpu",
            "int8",
            ["Zavox"],
            '{"zavoks": "Zavox"}',
            True,
            500,
        ) is True
        assert await remote.call_get_status() == ["idle", "small", "KEY_F9", ""]  # type: ignore[attr-defined]

        with pytest.raises(DBusError):
            await remote.call_set_config(  # type: ignore[attr-defined]
                "bad-model",
                "KEY_F9",
                "en",
                "translate",
                120.0,
                "hold",
                "cpu",
                "int8",
                [],
                "{}",
                True,
                300,
            )
    finally:
        client_bus.disconnect()
        server_bus.disconnect()
