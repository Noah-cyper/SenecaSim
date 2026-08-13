"""Shared Modbus datastore + register-write logic for TCP and RTU adapters.

Holds a ModbusServerContext (one slave context per unit id) and translates
profile-driven Samples into register writes. An unresponsive fault takes a slave
off the bus so a real client sees an error/timeout for that unit id.
"""
from __future__ import annotations

from typing import Optional

from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
from pymodbus.exceptions import NoSuchSlaveException

from core.device_engine.device import register_offset
from core.models import Sample
from core.protocol_engine.adapter import ProtocolAdapter

_FC_HOLDING = 3
_FC_INPUT = 4
_TABLE_FC = {"holding": _FC_HOLDING, "input": _FC_INPUT}
_BLOCK_SIZE = 1000


class _OfflineAwareServerContext(ModbusServerContext):
    """NoSuchSlaveException for offline slaves => real error response to client."""

    def __init__(self, slaves, offline: set[int]):
        super().__init__(slaves=slaves, single=False)
        self._offline = offline

    def __getitem__(self, slave_id):
        if slave_id in self._offline:
            raise NoSuchSlaveException(f"slave {slave_id} offline")
        return super().__getitem__(slave_id)


def _new_slave() -> ModbusSlaveContext:
    return ModbusSlaveContext(
        hr=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
        ir=ModbusSequentialDataBlock(0, [0] * _BLOCK_SIZE),
        zero_mode=True,
    )


class ModbusDatastoreAdapter(ProtocolAdapter):
    """Base adapter owning the datastore; transport lives in subclasses."""

    def __init__(self, slave_ids: Optional[list[int]] = None) -> None:
        self._slave_ids = slave_ids or [1]
        self._offline: set[int] = set()
        self._slaves: dict[int, ModbusSlaveContext] = {sid: _new_slave() for sid in self._slave_ids}
        self._context = _OfflineAwareServerContext(self._slaves, self._offline)
        self._running = False

    @property
    def context(self) -> _OfflineAwareServerContext:
        return self._context

    def bind_slave(self, slave_id: int) -> None:
        if slave_id not in self._slaves:
            self._slaves[slave_id] = _new_slave()
            self._context = _OfflineAwareServerContext(self._slaves, self._offline)

    def is_running(self) -> bool:
        return self._running

    def update(self, sample: Sample) -> None:
        if sample.register is None:
            return
        slave_id = sample.slave_id
        self.bind_slave(slave_id)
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
