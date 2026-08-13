"""Real Modbus TCP server adapter (pymodbus async).

A genuine Modbus TCP server: any external client (pymodbus, modpoll, QModMaster,
a real PLC) can connect and read/write. Register values are pushed from the
simulation loop via update(sample); the layout comes from each channel's
profile, never a fixed map. Datastore/fault logic is shared with the RTU adapter
in protocols/modbus_common.py.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pymodbus.server import ModbusTcpServer

from core.protocol_engine.adapter import AdapterStatus
from protocols.modbus_common import ModbusDatastoreAdapter


class ModbusTcpAdapter(ModbusDatastoreAdapter):
    kind = "modbus_tcp"

    def __init__(self, host: str = "0.0.0.0", port: int = 5020,
                 slave_ids: Optional[list[int]] = None) -> None:
        super().__init__(slave_ids=slave_ids)
        self.host = host
        self.port = port
        self._server: Optional[ModbusTcpServer] = None
        self._serve_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self._running:
            return
        self._server = ModbusTcpServer(context=self._context, address=(self.host, self.port))
        self._serve_task = asyncio.create_task(self._server.serve_forever())
        await asyncio.sleep(0.1)  # let the listener bind
        self._running = True

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._server is not None:
            await self._server.shutdown()
        if self._serve_task is not None:
            self._serve_task.cancel()
            try:
                await self._serve_task
            except (asyncio.CancelledError, Exception):
                pass
        self._server = None
        self._serve_task = None

    def bind_slave(self, slave_id: int) -> None:
        super().bind_slave(slave_id)
        if self._server is not None:
            self._server.context = self._context

    def _client_count(self) -> int:
        if self._server is None:
            return 0
        try:
            return len(getattr(self._server, "active_connections", {}) or {})
        except Exception:
            return 0

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            kind=self.kind, running=self._running, enabled=self._running,
            detail=f"tcp://{self.host}:{self.port}",
            clients=self._client_count(),
            extra={
                "transport": "Ethernet",
                "address": f"{self.host}:{self.port}",
                "unit_ids": sorted(self._slaves.keys()),
                "offline": sorted(self._offline),
                "hint": "Point your SCADA/PLC Modbus TCP master here (unit/slave id + register).",
            },
        )
