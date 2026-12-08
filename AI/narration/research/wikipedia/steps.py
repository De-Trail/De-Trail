"""Public wikipedia research contract."""
from typing import Protocol, runtime_checkable
from narration.research.steps import ResearchStep


@runtime_checkable
class WikipediaResearchStep(ResearchStep, Protocol):
    pass
