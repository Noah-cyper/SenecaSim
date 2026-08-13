"""Reusable builders for the MVP / example project.

Used by the automated acceptance test, the backend default project, and the
example project file. A pressure sensor (0-10 bar, 4-20 mA) drives Z-8AI AI1,
exposed over Modbus TCP register 40001.
"""
from __future__ import annotations

from core.models import (
    ChannelConfig,
    Connection,
    DeviceInstance,
    ModbusTcpConfig,
    Project,
    ProjectMode,
    Range,
    Sensor,
    SignalMode,
)


def build_mvp_project(port: int = 5020, enabled: bool = False) -> Project:
    sensor = Sensor(
        id="sensor_pressure",
        name="Pressure sensor",
        quantity="pressure",
        eng_unit="bar",
        eng_min=0.0,
        eng_max=10.0,
        signal_type="4-20mA",
        mode=SignalMode.MANUAL,
        value=0.0,
    )
    device = DeviceInstance(
        id="dev_z8ai",
        profile_ref="SENECA/Z-8AI",
        name="Z-8AI #1",
        slave_id=1,
        channels=[
            ChannelConfig(
                channel_id="AI1",
                signal_type="4-20mA",
                eng_range=Range(min=0, max=10, unit="bar"),
                source_sensor_id="sensor_pressure",
            )
        ],
    )
    return Project(
        id="mvp",
        name="MVP: pressure -> Z-8AI -> Modbus TCP",
        mode=ProjectMode.SIMULATION,
        sensors=[sensor],
        devices=[device],
        connections=[Connection(sensor_id="sensor_pressure", device_id="dev_z8ai", channel_id="AI1")],
        protocols=[ModbusTcpConfig(enabled=enabled, host="127.0.0.1", port=port)],
    )
