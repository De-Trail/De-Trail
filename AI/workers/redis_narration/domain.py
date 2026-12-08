from dataclasses import dataclass
from narration.domain import Position, Preferences

@dataclass(frozen=True)
class MappedRequest:
    session_id: str
    position: Position
    preferences: Preferences
    narration: bool
