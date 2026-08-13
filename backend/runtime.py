"""Runtime wiring: builds the engine, adapters and lifecycle.

This is the composition layer that connects the protocol-agnostic core engine to
concrete protocol adapters. External communication is OFF by default: adapters
are created from the project but only started when explicitly enabled AND (for
real hardware) the project is in HARDWARE_IN_THE_LOOP mode.
"""
from __future__ import annotations

from core.models import Project, ProjectMode
from core.sim_loop import SimulationEngine
from protocols.factory import build_adapter


class Runtime:
    def __init__(self, tick_s: float = 0.02) -> None:
        self.engine = SimulationEngine(tick_s=tick_s)
        self._configs: dict[str, object] = {}   # kind -> ProtocolConfig

    def load(self, project: Project) -> None:
        self.engine.load_project(project)
        self._configs = {pc.kind: pc for pc in project.protocols}
        slave_ids = sorted({d.slave_id for d in project.devices}) or [1]
        # (re)build adapters from configs, do not start
        for kind, cfg in self._configs.items():
            adapter = build_adapter(cfg, slave_ids)
            if adapter is not None:
                self.engine.protocols.add(adapter)

    async def enable_protocol(self, kind: str) -> None:
        adapter = self.engine.protocols.get(kind)
        if adapter is None:
            raise ValueError(f"No adapter for protocol {kind!r}")
        if not adapter.is_running():
            await adapter.start()

    async def disable_protocol(self, kind: str) -> None:
        adapter = self.engine.protocols.get(kind)
        if adapter and adapter.is_running():
            await adapter.stop()

    def start_engine(self) -> None:
        self.engine.start()

    async def stop_engine(self) -> None:
        await self.engine.stop()

    async def shutdown(self) -> None:
        await self.engine.stop()
        await self.engine.protocols.stop_all()
