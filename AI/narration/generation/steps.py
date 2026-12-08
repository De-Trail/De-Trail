"""Public generation stage contract."""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from narration.generation.domain import GenerationRequest
from narration.domain import Narration


@runtime_checkable
class GenerationStep(Protocol):
    async def generate(self, request: GenerationRequest) -> Narration: ...
