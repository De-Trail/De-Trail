"""Public discovery stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from narration.discovery.domain import DiscoveryRequest, DiscoveryResult


@runtime_checkable
class DiscoveryStep(Protocol):
    async def discover(self, request: DiscoveryRequest) -> DiscoveryResult: ...
