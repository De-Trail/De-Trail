"""Storage outcomes and read requests, independent of SQL row layout."""
from dataclasses import dataclass
from enum import Enum
from narration.domain import Fact, Position
from narration.models.domain import Embedding

class WriteStatus(str, Enum):
    CREATED = 'created'
    MERGED = 'merged'
    EXISTING = 'existing'

@dataclass(frozen=True)
class FactWriteResult:
    fact: Fact
    status: WriteStatus
    observation_id: str
    similarity: float | None = None

@dataclass(frozen=True)
class FactQuery:
    subject_ids: tuple[str, ...]
    excluded_fact_ids: frozenset[str] = frozenset()
    preference_embedding: Embedding | None = None
    limit: int = 20
