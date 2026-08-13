"""Factory that turns a ProtocolConfig into a concrete ProtocolAdapter.

Kept out of core/ so the engine stays protocol-agnostic. Adding a new protocol
means adding an adapter and a branch here, never touching the engine.
"""
from __future__ import annotations

from core.models import ProtocolConfig
from core.protocol_engine.adapter import ProtocolAdapter


def build_adapter(cfg: ProtocolConfig, slave_ids: list[int]) -> ProtocolAdapter | None:
    kind = cfg.kind
    if kind == "modbus_tcp":
        from protocols.modbus_tcp import ModbusTcpAdapter
        return ModbusTcpAdapter(host=cfg.host, port=cfg.port, slave_ids=slave_ids)
    if kind == "modbus_rtu":
        from protocols.modbus_rtu import ModbusRtuAdapter
        return ModbusRtuAdapter(
            port=cfg.port, baud=cfg.baud, parity=cfg.parity,
            stop_bits=cfg.stop_bits, data_bits=cfg.data_bits, slave_ids=slave_ids,
        )
    if kind == "mqtt":
        from protocols.mqtt import MqttAdapter
        return MqttAdapter(
            host=cfg.host, port=cfg.port, username=cfg.username,
            password=cfg.password, tls=cfg.tls, topic=cfg.topic,
            payload_template=cfg.payload_template,
        )
    if kind == "opcua":
        from protocols.opcua import OpcUaAdapter
        return OpcUaAdapter(endpoint=cfg.endpoint, namespace=cfg.namespace)
    return None
