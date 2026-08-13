"""Modbus RTU server adapter (pymodbus + pyserial).

Same profile-driven datastore as the TCP adapter, exposed over a serial line.
Works with a real serial port or a virtual pair (socat / com0com). Degrades
gracefully: if the port cannot be opened it reports not-running instead of
crashing, so the rest of the simulator keeps working headless/CI.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from core.protocol_engine.adapter import AdapterStatus
from protocols.modbus_common import ModbusDatastoreAdapter

_PARITY = {"none": "N", "even": "E", "odd": "O", "N": "N", "E": "E", "O": "O"}


class ModbusRtuAdapter(ModbusDatastoreAdapter):
    kind = "modbus_rtu"

    def __init__(self, port: str = "/dev/ttyUSB0", baud: int = 19200,
                 parity: str = "E", stop_bits: int = 1, data_bits: int = 8,
                 slave_ids: Optional[list[int]] = None) -> None:
        super().__init__(slave_ids=slave_ids)
        self.port = port
        self.baud = baud
        self.parity = _PARITY.get(str(parity), "E")
        self.stop_bits = stop_bits
        self.data_bits = data_bits
        self._server = None
        self._serve_task: Optional[asyncio.Task] = None
        self._error: str = ""

    async def start(self) -> None:
        if self._running:
            return
        try:
            # Pre-check the serial port so an unavailable port degrades cleanly
            # instead of failing asynchronously inside serve_forever().
            import serial
            serial.Serial(self.port).close()
            from pymodbus.server import ModbusSerialServer
            self._server = ModbusSerialServer(
                context=self._context, port=self.port, baudrate=self.baud,
                parity=self.parity, stopbits=self.stop_bits, bytesize=self.data_bits,
            )
            self._serve_task = asyncio.create_task(self._server.serve_forever())
            await asyncio.sleep(0.1)
            self._running = True
            self._error = ""
        except Exception as exc:  # no serial port available
            self._error = f"serial port unavailable: {exc}"
            self._running = False

    async def stop(self) -> None:
        self._running = False
        if self._server is not None:
            try:
                await self._server.shutdown()
            except Exception:
                pass
        if self._serve_task is not None:
            self._serve_task.cancel()
            try:
                await self._serve_task
            except (asyncio.CancelledError, Exception):
                pass
        self._server = None
        self._serve_task = None

    def status(self) -> AdapterStatus:
        frame = f"{self.data_bits}{self.parity}{self.stop_bits}"
        return AdapterStatus(
            kind=self.kind, running=self._running, enabled=self._running,
            detail=f"rtu://{self.port}@{self.baud} {frame}",
            extra={
                "transport": "RS485",
                "address": f"{self.port} @ {self.baud} {frame}",
                "unit_ids": sorted(self._slaves.keys()),
                "error": self._error,
                "hint": "Wire your SCADA RS485 master to this serial port (same baud/parity, matching slave id).",
            },
        )
