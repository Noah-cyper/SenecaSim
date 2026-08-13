"""OPC UA server adapter (asyncua) — scaffold with a working node mapping.

Node mapping design: each device becomes an OPC UA Object under the server's
namespace; each channel becomes a Variable holding its engineering value, with
companion variables for physical value, raw value and status. The address space
mirrors the Modbus layout so a client sees the same live data over either
protocol.

If asyncua is not installed the adapter degrades gracefully (reports the missing
dependency) so the rest of the simulator runs. The full implementation follows
the MVP per spec section 8.
"""
from __future__ import annotations

from core.models import Sample
from core.protocol_engine.adapter import AdapterStatus, ProtocolAdapter

try:
    from asyncua import Server, ua  # noqa: F401
    _HAVE_ASYNCUA = True
except Exception:
    _HAVE_ASYNCUA = False


class OpcUaAdapter(ProtocolAdapter):
    kind = "opcua"

    def __init__(self, endpoint: str = "opc.tcp://0.0.0.0:4840/senecasim/",
                 namespace: str = "http://senecasim") -> None:
        self.endpoint = endpoint
        self.namespace = namespace
        self._server = None
        self._running = False
        self._idx = None
        self._nodes: dict[tuple[str, str], object] = {}
        self._latest: dict[tuple[str, str], float] = {}

    async def start(self) -> None:
        if self._running:
            return
        if not _HAVE_ASYNCUA:
            # scaffold mode: no dependency, keep a local cache so the mapping and
            # status are inspectable/testable without the library.
            self._running = True
            return
        from asyncua import Server
        self._server = Server()
        await self._server.init()
        self._server.set_endpoint(self.endpoint)
        self._idx = await self._server.register_namespace(self.namespace)
        await self._server.start()
        self._running = True

    async def stop(self) -> None:
        self._running = False
        if self._server is not None:
            try:
                await self._server.stop()
            except Exception:
                pass
        self._server = None
        self._nodes.clear()

    def is_running(self) -> bool:
        return self._running

    async def _ensure_node(self, sample: Sample):
        key = (sample.device_id, sample.channel_id)
        if key in self._nodes or self._server is None or self._idx is None:
            return self._nodes.get(key)
        objects = self._server.nodes.objects
        dev = await objects.add_object(self._idx, sample.device_id)
        var = await dev.add_variable(
            self._idx, sample.channel_id, float(sample.eng_value))
        await var.set_writable(False)
        self._nodes[key] = var
        return var

    def update(self, sample: Sample) -> None:
        key = (sample.device_id, sample.channel_id)
        self._latest[key] = sample.eng_value
        if not _HAVE_ASYNCUA or self._server is None:
            return
        # asyncua writes are async; schedule without blocking the tick.
        import asyncio
        node = self._nodes.get(key)
        if node is not None:
            asyncio.create_task(node.write_value(float(sample.eng_value)))
        else:
            asyncio.create_task(self._ensure_node(sample))

    def node_map(self) -> dict[str, float]:
        return {f"{d}.{c}": v for (d, c), v in self._latest.items()}

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            kind=self.kind, running=self._running, enabled=self._running,
            detail=self.endpoint,
            extra={
                "transport": "Ethernet",
                "address": self.endpoint,
                "have_asyncua": _HAVE_ASYNCUA,
                "mode": "server" if _HAVE_ASYNCUA else "scaffold",
                "nodes": list(self.node_map().keys()),
                "hint": "Connect your SCADA OPC UA client to this endpoint URL.",
            },
        )
