"""Public area research contract."""
from typing import Protocol, runtime_checkable
from narration.research.steps import ResearchStep


@runtime_checkable
class AreaResearchStep(ResearchStep, Protocol):
    pass
