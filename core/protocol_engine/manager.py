"""ProtocolManager owns enabled adapters and fans out updates each tick."""
from __future__ import annotations

from core.models import Sample

from .adapter import AdapterStatus, ProtocolAdapter


class ProtocolManager:
    def __init__(self) -> None:
        self._adapters: dict[str, ProtocolAdapter] = {}

    def add(self, adapter: ProtocolAdapter) -> None:
        self._adapters[adapter.kind] = adapter

    def get(self, kind: str) -> ProtocolAdapter | None:
        return self._adapters.get(kind)

    @property
    def adapters(self) -> list[ProtocolAdapter]:
        return list(self._adapters.values())

    async def start_all(self) -> None:
        for a in self._adapters.values():
            if not a.is_running():
                await a.start()

    async def stop_all(self) -> None:
        for a in self._adapters.values():
            if a.is_running():
                await a.stop()

    def update(self, sample: Sample) -> None:
        for a in self._adapters.values():
            if a.is_running():
                a.update(sample)

    def statuses(self) -> list[AdapterStatus]:
        return [a.status() for a in self._adapters.values()]
