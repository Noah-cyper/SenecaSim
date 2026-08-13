"""MQTT publisher adapter (paho-mqtt).

Publishes each channel sample to a broker with a configurable JSON payload
template. Degrades gracefully when no broker is reachable: start() attempts a
non-blocking connect; update() publishes if connected, otherwise no-ops. This
keeps the simulator usable headless/CI with no broker.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from core.models import Sample
from core.protocol_engine.adapter import AdapterStatus, ProtocolAdapter

try:
    import paho.mqtt.client as mqtt
    _HAVE_PAHO = True
except Exception:  # pragma: no cover
    _HAVE_PAHO = False


_DEFAULT_TEMPLATE = {
    "device": "{device}",
    "channel": "{channel}",
    "value": "{eng_value}",
    "unit": "{eng_unit}",
    "signal": "{physical_value}",
    "status": "{status}",
}


class MqttAdapter(ProtocolAdapter):
    kind = "mqtt"

    def __init__(self, host: str = "localhost", port: int = 1883,
                 username: Optional[str] = None, password: Optional[str] = None,
                 tls: bool = False, topic: str = "senecasim/{device}/{channel}",
                 payload_template: Optional[dict[str, Any]] = None) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.tls = tls
        self.topic = topic
        self.payload_template = payload_template or dict(_DEFAULT_TEMPLATE)
        self._client = None
        self._running = False
        self._connected = False

    async def start(self) -> None:
        if self._running:
            return
        if not _HAVE_PAHO:
            self._running = True
            return
        self._client = mqtt.Client()
        if self.username:
            self._client.username_pw_set(self.username, self.password or "")
        if self.tls:
            self._client.tls_set()

        def _on_connect(c, u, f, rc, *a):
            self._connected = rc == 0

        self._client.on_connect = _on_connect
        try:
            self._client.connect_async(self.host, self.port, keepalive=30)
            self._client.loop_start()
        except Exception:
            self._connected = False
        self._running = True

    async def stop(self) -> None:
        self._running = False
        self._connected = False
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
        self._client = None

    def is_running(self) -> bool:
        return self._running

    def _render_topic(self, sample: Sample) -> str:
        return self.topic.format(device=sample.device_id, channel=sample.channel_id)

    def _render_payload(self, sample: Sample) -> str:
        ctx = {
            "device": sample.device_id, "channel": sample.channel_id,
            "eng_value": sample.eng_value, "eng_unit": sample.eng_unit,
            "physical_value": sample.physical_value, "physical_unit": sample.physical_unit,
            "raw_value": sample.raw_value, "register": sample.register,
            "status": sample.status.value, "fault": sample.fault.value,
        }
        out: dict[str, Any] = {}
        for k, v in self.payload_template.items():
            if isinstance(v, str) and v.startswith("{") and v.endswith("}"):
                out[k] = ctx.get(v[1:-1], v)
            else:
                out[k] = v
        return json.dumps(out)

    def update(self, sample: Sample) -> None:
        if not self._running or self._client is None or not self._connected:
            return
        try:
            self._client.publish(self._render_topic(sample), self._render_payload(sample))
        except Exception:
            pass

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            kind=self.kind, running=self._running, enabled=self._running,
            detail=f"mqtt://{self.host}:{self.port}",
            clients=1 if self._connected else 0,
            extra={
                "transport": "Ethernet",
                "address": f"{self.host}:{self.port}",
                "topic": self.topic,
                "have_paho": _HAVE_PAHO,
                "connected": self._connected,
                "hint": "Subscribe your SCADA/cloud to this broker + topic (SenecaSim publishes JSON).",
            },
        )
