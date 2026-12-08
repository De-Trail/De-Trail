"""Public poi research contract."""
from typing import Protocol, runtime_checkable
from narration.research.steps import ResearchStep


@runtime_checkable
class PoiResearchStep(ResearchStep, Protocol):
    pass
