"""Public research stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from collections.abc import Awaitable, Callable
from narration.research.domain import ResearchRequest, ResearchResult

SourceReady = Callable[[ResearchResult], Awaitable[None]]


@runtime_checkable
class ResearchStep(Protocol):
    async def collect(self, request: ResearchRequest, *, on_source_ready: SourceReady | None = None) -> ResearchResult: ...
