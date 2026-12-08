from dataclasses import dataclass
from narration.domain import Fact, Lane, LocationContext, Preferences

@dataclass(frozen=True)
class RetrievalRequest:
    location: LocationContext
    preferences: Preferences
    lane: Lane
    excluded_fact_ids: frozenset[str] = frozenset()

@dataclass(frozen=True)
class RankedFact:
    fact: Fact
    similarity: float
    tag_match: bool
    score: float

@dataclass(frozen=True)
class SelectionResult:
    selected: Fact | None
    subject_name: str
    ranked: tuple[RankedFact, ...] = ()
