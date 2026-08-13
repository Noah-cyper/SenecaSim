"""Shared data models for SenecaSim (pydantic v2).

These names/fields are the contract between engine, protocols, API and UI.
The engine is manufacturer-independent: device behaviour comes from JSON
profiles, never from model-specific code.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Enumerations
# --------------------------------------------------------------------------- #
class ProjectMode(str, Enum):
    SIMULATION = "SIMULATION"
    HARDWARE_IN_THE_LOOP = "HARDWARE_IN_THE_LOOP"


class SignalMode(str, Enum):
    MANUAL = "manual"
    SLIDER = "slider"          # same as manual, but streamed live from the UI
    RAMP = "ramp"
    SINE = "sine"
    RANDOM = "random"
    SCENARIO = "scenario"
    EXTERNAL = "external"      # value driven by REAL field data pushed via /api/ingest


class ChannelStatus(str, Enum):
    NORMAL = "NORMAL"
    ALARM = "ALARM"
    FAULT = "FAULT"


class FaultState(str, Enum):
    NORMAL = "normal"
    DISCONNECTED = "disconnected"
    ZERO = "zero"
    UNDER_RANGE = "under_range"
    OVER_RANGE = "over_range"
    SHORT_CIRCUIT = "short_circuit"
    COMM_TIMEOUT = "comm_timeout"
    COMM_LOSS = "comm_loss"
    MODBUS_ERROR = "modbus_error"
    INVALID_REGISTER = "invalid_register"
    DEVICE_OFFLINE = "device_offline"
    POWER_FAILURE = "power_failure"


# --------------------------------------------------------------------------- #
# Configuration models
# --------------------------------------------------------------------------- #
class Range(BaseModel):
    min: float
    max: float
    unit: str = ""


class Sensor(BaseModel):
    """Virtual field source (the physical world upstream of a device channel)."""
    id: str
    name: str
    quantity: str = "generic"           # pressure, temperature, flow, ...
    eng_unit: str = ""
    eng_min: float = 0.0
    eng_max: float = 100.0
    signal_type: str = "4-20mA"
    mode: SignalMode = SignalMode.MANUAL
    mode_params: dict[str, Any] = Field(default_factory=dict)
    value: float = 0.0                  # current engineering value
    fault: FaultState = FaultState.NORMAL
    # For EXTERNAL mode: if a fresh reading is not ingested within this many
    # seconds the channel is treated as comm_loss (a real dead-signal fault).
    # 0 disables staleness checking.
    stale_after_s: float = 0.0
    source: str = "virtual"             # "virtual" | "external" (real field data)


class ChannelConfig(BaseModel):
    """A device channel wired for a project (profile channel + user overrides)."""
    channel_id: str
    type: str = "analog_input"
    signal_type: str = "4-20mA"
    input_range: Range = Field(default_factory=lambda: Range(min=4, max=20, unit="mA"))
    eng_range: Range = Field(default_factory=lambda: Range(min=0, max=10, unit="bar"))
    scaling: str = "linear"
    raw_map: str = "scaled_from_input"
    raw_scale: float = 1000.0
    raw_min: float = 0.0
    raw_max: float = 65535.0
    register: Optional[int] = None
    register_table: str = "holding"
    register_words: int = 1
    register_encoding: str = "uint16"
    alarm_lo: Optional[float] = None
    alarm_hi: Optional[float] = None
    source_sensor_id: Optional[str] = None


class DeviceInstance(BaseModel):
    """A device profile instantiated with user config."""
    id: str
    profile_ref: str                    # e.g. "SENECA/Z-8AI"
    name: str
    slave_id: int = 1
    comm_config: dict[str, Any] = Field(default_factory=dict)
    channels: list[ChannelConfig] = Field(default_factory=list)
    fault: FaultState = FaultState.NORMAL   # device-level fault (offline, power)


class ModbusTcpConfig(BaseModel):
    kind: Literal["modbus_tcp"] = "modbus_tcp"
    enabled: bool = False
    host: str = "0.0.0.0"
    port: int = 5020


class ModbusRtuConfig(BaseModel):
    kind: Literal["modbus_rtu"] = "modbus_rtu"
    enabled: bool = False
    port: str = "/dev/ttyUSB0"
    baud: int = 19200
    parity: str = "E"
    stop_bits: int = 1
    data_bits: int = 8


class MqttConfig(BaseModel):
    kind: Literal["mqtt"] = "mqtt"
    enabled: bool = False
    host: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    tls: bool = False
    topic: str = "senecasim/{device}/{channel}"
    payload_template: dict[str, Any] = Field(default_factory=dict)


class OpcUaConfig(BaseModel):
    kind: Literal["opcua"] = "opcua"
    enabled: bool = False
    endpoint: str = "opc.tcp://0.0.0.0:4840/senecasim/"
    namespace: str = "http://senecasim"


ProtocolConfig = ModbusTcpConfig | ModbusRtuConfig | MqttConfig | OpcUaConfig


class Connection(BaseModel):
    sensor_id: str
    device_id: str
    channel_id: str


class ScenarioStep(BaseModel):
    value: float
    duration_s: float


class Scenario(BaseModel):
    id: str
    sensor_id: str
    steps: list[ScenarioStep] = Field(default_factory=list)
    loop: bool = False


class Project(BaseModel):
    id: str = "default"
    name: str = "Untitled project"
    mode: ProjectMode = ProjectMode.SIMULATION
    devices: list[DeviceInstance] = Field(default_factory=list)
    sensors: list[Sensor] = Field(default_factory=list)
    connections: list[Connection] = Field(default_factory=list)
    protocols: list[ProtocolConfig] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    network: dict[str, Any] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Runtime models
# --------------------------------------------------------------------------- #
class Sample(BaseModel):
    """Per-channel, per-tick runtime result."""
    device_id: str
    channel_id: str
    eng_value: float = 0.0
    eng_unit: str = ""
    physical_value: float = 0.0         # e.g. mA / V
    physical_unit: str = ""
    raw_value: int = 0
    register: Optional[int] = None
    register_table: str = "holding"
    slave_id: int = 1
    status: ChannelStatus = ChannelStatus.NORMAL
    fault: FaultState = FaultState.NORMAL
    responsive: bool = True             # False => adapter must not answer (real timeout)
    timestamp: float = 0.0
