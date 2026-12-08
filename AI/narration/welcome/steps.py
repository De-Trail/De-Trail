"""Public welcome stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from narration.welcome.domain import WelcomeRequest, WelcomeResult


@runtime_checkable
class WelcomeStep(Protocol):
    async def prepare(self, request: WelcomeRequest) -> WelcomeResult: ...
