from dataclasses import dataclass
from narration.domain import Narration

@dataclass(frozen=True)
class ReadyNarration:
    narration: Narration
    ready_sequence: int

@dataclass(frozen=True)
class QueueState:
    ready: tuple[ReadyNarration, ...]
    closed: bool = False
