"""Real Modbus TCP server adapter (pymodbus async).

This is a genuine Modbus TCP server: any external client (pymodbus client,
modpoll, QModMaster, a real PLC) can connect and read/write. Register values
are pushed from the simulation loop via update(sample); the layout comes from
each channel's profile, never a fixed map.

Fault handling is done at the protocol surface so the client observes it for
real:
- responsive faults (disconnected/zero) simply write the fault raw value.
- unresponsive faults (device_offline/comm_loss) take the slave off the bus, so
  the client gets a real Modbus error / timeout for that unit id.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
from pymodbus.exceptions import NoSuchSlaveException
from pymodbus.server import ModbusTcpServer

from core.models import Sample
from core.protocol_engine.adapter import AdapterStatus, ProtocolAdapter
from core.device_engine.device import register_offset

# Modbus function code used to write holding registers in the datastore.
_FC_HOLDING = 3
_FC_INPUT = 4
_TABLE_FC = {"holding": _FC_HOLDING, "input": _FC_INPUT}
_BLOCK_SIZE = 1000  # registers per table per slave


class _OfflineAwareServerContext(ModbusServerContext):
    """Server context that reports a slave as absent while it is 'offline'.

    A NoSuchSlaveException here makes pymodbus answer the client with a real
    error response, which is exactly what a PLC sees when a device drops off
    the bus.
    """

    def __init__(self, slaves, offline: set[int]):
        super().__init__(slaves=slaves, single=False)
        self._offline = offline

    def __getitem__(self, slave_id):
        if slave_id in self._offline:
            raise NoSuchSlaveException(f"slave {slave_id} offline")
        return super().__getitem__(slave_id)


class ModbusTcpAdapter(ProtocolAdapter):
    kind = "modbus_tcp"

    def __init__(self, host: str = "0.0.0.0", port: int = 5020,
                 slave_ids: Optional[list[int]] = None) -> None:
        self.host = host
        self.port = port
        self._slave_ids = slave_ids or [1]
        self._offline: set[int] = set()
        self._slaves: dict[int, ModbusSlaveContext] = {}
        for sid in self._slave_ids:
            self._slaves[sid] = ModbusSlaveContext(
                hr=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
                ir=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
                zero_mode=True,
            )
        self._context = _OfflineAwareServerContext(self._slaves, self._offline)
        self._server: Optional[ModbusTcpServer] = None
        self._serve_task: Optional[asyncio.Task] = None
        self._running = False

    # -- lifecycle -------------------------------------------------------- #
    async def start(self) -> None:
        if self._running:
            return
        self._server = ModbusTcpServer(
            context=self._context,
            address=(self.host, self.port),
        )
        self._serve_task = asyncio.create_task(self._server.serve_forever())
        # give the listener a moment to bind
        for _ in range(50):
            if getattr(self._server, "serving", None) is not None:
                try:
                    if self._server.serving.done() is False:
                        break
                except Exception:
                    break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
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

    def is_running(self) -> bool:
        return self._running

    # -- data ------------------------------------------------------------- #
    def bind_slave(self, slave_id: int) -> None:
        """Ensure a slave context exists (used when a device is added)."""
        if slave_id not in self._slaves:
            self._slaves[slave_id] = ModbusSlaveContext(
                hr=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
                ir=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
                zero_mode=True,
            )
            self._context = _OfflineAwareServerContext(self._slaves, self._offline)
            if self._server is not None:
                self._server.context = self._context

    def update(self, sample: Sample) -> None:
        if sample.register is None:
            return
        slave_id = sample.slave_id
        self.bind_slave(slave_id)

        # An unresponsive fault takes the whole slave off the bus.
        if not sample.responsive:
            self._offline.add(slave_id)
            return
        self._offline.discard(slave_id)

        offset = register_offset(sample.register, sample.register_table)
        fc = _TABLE_FC.get(sample.register_table, _FC_HOLDING)
        ctx = self._slaves.get(slave_id)
        if ctx is None or offset < 0 or offset >= _BLOCK_SIZE:
            return
        ctx.setValues(fc, offset, [int(sample.raw_value) & 0xFFFF])

    # -- status ----------------------------------------------------------- #
    def status(self) -> AdapterStatus:
        return AdapterStatus(
            kind=self.kind,
            running=self._running,
            enabled=self._running,
            detail=f"tcp://{self.host}:{self.port}",
            extra={"slaves": self._slave_ids, "offline": sorted(self._offline)},
        )
