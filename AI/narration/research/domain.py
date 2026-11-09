"""Research output before canonical storage IDs and semantic deduplication."""
from dataclasses import dataclass
from narration.domain import Area, FactContext, LocationContext, Place

@dataclass(frozen=True)
class ResearchSource:
    source_id: str
    url: str
    title: str
    evidence_text: str
    evidence_kind: str
    provider: str

@dataclass(frozen=True)
class FactDraft:
    subject_id: str
    content: str
    topic: str
    source_ids: tuple[str, ...]
    context: str = ''
    tags: tuple[str, ...] = ()
    subtopic: str = ''

@dataclass(frozen=True)
class SourceExcerpt:
    subject_id: str
    source_id: str
    content: str
    topic: str
    section_heading: str
    section_order: int

@dataclass(frozen=True)
class ResearchRequest:
    location: LocationContext

@dataclass(frozen=True)
class ResearchResult:
    worker: str
    areas: tuple[Area, ...] = ()
    places: tuple[Place, ...] = ()
    sources: tuple[ResearchSource, ...] = ()
    facts: tuple[FactDraft, ...] = ()
    excerpts: tuple[SourceExcerpt, ...] = ()
    errors: tuple[str, ...] = ()
    reports: tuple[dict, ...] = ()
    stored: bool = False
