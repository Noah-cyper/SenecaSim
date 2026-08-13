"""MVP acceptance test (spec section 9).

Spins up the REAL Modbus TCP server and asserts, with a real in-process Modbus
client, that a virtual pressure sensor -> Z-8AI -> register 40001 behaves like
field hardware:

  1) 6.5 bar -> 14.40 mA -> raw 14400 -> register 40001 = 14400
  2) slider 6.5 -> 8.0 bar -> client reads 16800 within a tick
  3) disconnected -> client reads 0
"""
import asyncio

import pytest
from pymodbus.client import AsyncModbusTcpClient

from backend.runtime import Runtime
from core.example_project import build_mvp_project
from core.models import FaultState, SignalMode


async def _read_40001(client) -> int:
    # register 40001 (holding) -> 0-based offset 0
    rr = await client.read_holding_registers(0, count=1, slave=1)
    assert not rr.isError(), f"modbus read error: {rr}"
    return rr.registers[0]


async def _settle(rt: Runtime, ticks: int = 3):
    for _ in range(ticks):
        await asyncio.sleep(rt.engine.tick_s * 2)


@pytest.mark.asyncio
async def test_mvp_acceptance(free_port):
    rt = Runtime(tick_s=0.02)
    rt.load(build_mvp_project(port=free_port, enabled=True))

    # External comms are off by default; enable Modbus TCP explicitly.
    await rt.enable_protocol("modbus_tcp")
    rt.start_engine()
    try:
        # --- 1) 6.5 bar => 14.40 mA => raw 14400 --------------------------- #
        rt.engine.set_sensor_value("sensor_pressure", 6.5)
        sample = rt.engine.tick()  # deterministic single tick
        ai1 = next(s for s in sample if s.channel_id == "AI1")
        assert ai1.physical_value == pytest.approx(14.40, abs=1e-6)
        assert ai1.raw_value == 14400
        assert ai1.register == 40001

        # --- 2) real external client reads 40001 = 14400 ------------------- #
        client = AsyncModbusTcpClient("127.0.0.1", port=free_port)
        await client.connect()
        assert client.connected
        await _settle(rt)
        assert await _read_40001(client) == 14400

        # --- 3) slider 6.5 -> 8.0 bar => client reads 16800 within a tick -- #
        rt.engine.set_sensor_mode("sensor_pressure", SignalMode.SLIDER)
        rt.engine.set_sensor_value("sensor_pressure", 8.0)
        await _settle(rt)
        assert await _read_40001(client) == 16800  # 16.80 mA * 1000

        # --- 4) disconnected => client reads 0 ----------------------------- #
        rt.engine.set_sensor_fault("sensor_pressure", FaultState.DISCONNECTED)
        await _settle(rt)
        assert await _read_40001(client) == 0

        # recover
        rt.engine.set_sensor_fault("sensor_pressure", FaultState.NORMAL)
        await _settle(rt)
        assert await _read_40001(client) == 16800

        client.close()
    finally:
        await rt.shutdown()
