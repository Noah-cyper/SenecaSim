"""ProtocolAdapter abstraction.

Device logic never depends on a protocol. Every protocol (Modbus TCP/RTU, MQTT,
OPC UA) implements this interface. The same virtual device can be exposed over
any of them, or several at once.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from core.models import Sample


@dataclass
class AdapterStatus:
    kind: str
    running: bool = False
    enabled: bool = False
    detail: str = ""
    clients: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


class ProtocolAdapter(ABC):
    """Common interface for all protocol adapters."""

    kind: str = "base"

    @abstractmethod
    async def start(self) -> None:
        ...

    @abstractmethod
    async def stop(self) -> None:
        ...

    @abstractmethod
    def is_running(self) -> bool:
        ...

    @abstractmethod
    def update(self, sample: Sample) -> None:
        """Push a new value for one device/channel into the protocol surface."""
        ...

    @abstractmethod
    def status(self) -> AdapterStatus:
        ...
