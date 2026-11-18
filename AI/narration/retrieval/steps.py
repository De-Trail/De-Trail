"""Public retrieval stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from narration.retrieval.domain import RetrievalRequest, SelectionResult


@runtime_checkable
class RetrievalStep(Protocol):
    async def select_next(self, request: RetrievalRequest) -> SelectionResult: ...
