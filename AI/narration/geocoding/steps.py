"""Public geocoding stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from narration.domain import Position
from narration.geocoding.domain import GeocodingResult


@runtime_checkable
class GeocodingStep(Protocol):
    async def resolve(self, position: Position) -> GeocodingResult: ...
