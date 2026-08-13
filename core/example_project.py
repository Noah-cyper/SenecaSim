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
    ModbusRtuConfig,
    ModbusTcpConfig,
    MqttConfig,
    OpcUaConfig,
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


def build_default_project(tcp_port: int = 5020,
                          rtu_port: str = "/dev/ttyUSB0") -> Project:
    """The backend's default project: the MVP chain PLUS every SCADA-facing
    connection endpoint pre-configured and ready to arm.

    All endpoints are present so integrating a SCADA is "connect the two ports":
    enable the one you need and point the SCADA at the address shown in the HMI.
    External comms stay OFF (enabled=false) until deliberately armed (spec safety
    rule); arming is a single click/POST.
    """
    project = build_mvp_project(port=tcp_port, enabled=False)
    project.id = "default"
    project.name = "Default: Z-8AI with SCADA endpoints ready (Ethernet / RS485 / MQTT / OPC UA)"
    project.protocols = [
        # Ethernet — Modbus TCP server (SCADA/PLC connects as master)
        ModbusTcpConfig(enabled=False, host="0.0.0.0", port=tcp_port),
        # RS485 — Modbus RTU serial slave (bind to a real or virtual COM port)
        ModbusRtuConfig(enabled=False, port=rtu_port, baud=19200, parity="E", stop_bits=1),
        # MQTT — publish live values to a broker/cloud
        MqttConfig(enabled=False, host="localhost", port=1883,
                   topic="senecasim/{device}/{channel}"),
        # OPC UA — server endpoint for SCADA OPC UA clients
        OpcUaConfig(enabled=False, endpoint="opc.tcp://0.0.0.0:4840/senecasim/"),
    ]
    return project
