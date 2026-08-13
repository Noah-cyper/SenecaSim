"""Modbus with multiple channels/devices and real offline behaviour."""
import asyncio

import pytest
from pymodbus.client import AsyncModbusTcpClient

from backend.runtime import Runtime
from core.models import (
    ChannelConfig,
    Connection,
    DeviceInstance,
    FaultState,
    ModbusTcpConfig,
    Project,
    Range,
    Sensor,
    SignalMode,
)


def _two_device_project(port: int) -> Project:
    s1 = Sensor(id="s1", name="p1", eng_unit="bar", eng_min=0, eng_max=10, value=5.0)
    s2 = Sensor(id="s2", name="p2", eng_unit="bar", eng_min=0, eng_max=10, value=10.0)
    d1 = DeviceInstance(
        id="d1", profile_ref="SENECA/Z-8AI", name="A", slave_id=1,
        channels=[ChannelConfig(channel_id="AI1", eng_range=Range(min=0, max=10, unit="bar"),
                                source_sensor_id="s1")],
    )
    d2 = DeviceInstance(
        id="d2", profile_ref="SENECA/Z-8AI", name="B", slave_id=2,
        channels=[ChannelConfig(channel_id="AI1", eng_range=Range(min=0, max=10, unit="bar"),
                                source_sensor_id="s2")],
    )
    return Project(
        id="multi", sensors=[s1, s2], devices=[d1, d2],
        connections=[
            Connection(sensor_id="s1", device_id="d1", channel_id="AI1"),
            Connection(sensor_id="s2", device_id="d2", channel_id="AI1"),
        ],
        protocols=[ModbusTcpConfig(enabled=True, host="127.0.0.1", port=port)],
    )


@pytest.mark.asyncio
async def test_two_devices_and_offline(free_port):
    rt = Runtime(tick_s=0.02)
    rt.load(_two_device_project(free_port))
    await rt.enable_protocol("modbus_tcp")
    rt.start_engine()
    try:
        client = AsyncModbusTcpClient("127.0.0.1", port=free_port)
        await client.connect()
        for _ in range(4):
            await asyncio.sleep(0.04)

        # slave 1: 5 bar -> 12 mA -> raw 12000 ; slave 2: 10 bar -> 20 mA -> raw 20000
        rr1 = await client.read_holding_registers(0, count=1, slave=1)
        rr2 = await client.read_holding_registers(0, count=1, slave=2)
        assert rr1.registers[0] == 12000
        assert rr2.registers[0] == 20000

        # take device 2 offline -> real Modbus error for slave 2, slave 1 still fine
        rt.engine.set_device_fault("d2", FaultState.DEVICE_OFFLINE)
        for _ in range(4):
            await asyncio.sleep(0.04)
        rr2b = await client.read_holding_registers(0, count=1, slave=2)
        assert rr2b.isError()
        rr1b = await client.read_holding_registers(0, count=1, slave=1)
        assert not rr1b.isError() and rr1b.registers[0] == 12000

        # write support: client writes slave 1 register, server accepts it
        wr = await client.write_register(5, 4242, slave=1)
        assert not wr.isError()
        rrw = await client.read_holding_registers(5, count=1, slave=1)
        assert rrw.registers[0] == 4242

        client.close()
    finally:
        await rt.shutdown()
