"""MQTT / RTU / OPC UA adapters degrade gracefully and share the interface."""
import pytest

from core.models import Sample
from protocols.mqtt import MqttAdapter
from protocols.modbus_rtu import ModbusRtuAdapter
from protocols.opcua import OpcUaAdapter


def _sample() -> Sample:
    return Sample(device_id="d1", channel_id="AI1", eng_value=6.5, eng_unit="bar",
                  physical_value=14.4, physical_unit="mA", raw_value=14400, register=40001)


@pytest.mark.asyncio
async def test_mqtt_no_broker_is_safe():
    a = MqttAdapter(host="127.0.0.1", port=1, topic="t/{device}/{channel}")
    await a.start()
    a.update(_sample())          # no broker => no-op, must not raise
    assert a.is_running()
    st = a.status()
    assert st.kind == "mqtt"
    await a.stop()


def test_mqtt_payload_render():
    a = MqttAdapter(payload_template={"device": "{device}", "value": "{eng_value}", "u": "{eng_unit}"})
    import json
    payload = json.loads(a._render_payload(_sample()))
    assert payload == {"device": "d1", "value": 6.5, "u": "bar"}
    assert a._render_topic(_sample()) == "senecasim/d1/AI1"


@pytest.mark.asyncio
async def test_rtu_missing_port_degrades():
    a = ModbusRtuAdapter(port="/dev/does-not-exist-xyz", baud=19200)
    await a.start()
    # no serial port in CI => not running, but no crash
    assert a.is_running() is False
    assert "unavailable" in a.status().extra["error"]
    await a.stop()


@pytest.mark.asyncio
async def test_opcua_scaffold_maps_nodes():
    a = OpcUaAdapter()
    await a.start()
    a.update(_sample())
    assert a.node_map() == {"d1.AI1": 6.5}
    assert a.status().kind == "opcua"
    await a.stop()
