"""Values used by the deterministic welcome stage."""
from dataclasses import dataclass
from narration.domain import LocationContext


@dataclass(frozen=True)
class WelcomeRequest:
    location: LocationContext
    language: str


@dataclass(frozen=True)
class WelcomeResult:
    text: str
    place_name: str
    language: str
