from dataclasses import dataclass
from narration.domain import Fact, Lane, Narration, Preferences

@dataclass(frozen=True)
class GenerationRequest:
    fact: Fact
    subject_name: str
    lane: Lane
    preferences: Preferences
    previous_completed: Narration | None = None
    currently_playing: Narration | None = None
    used_fact_ids: frozenset[str] = frozenset()
    session_id: str = ''
