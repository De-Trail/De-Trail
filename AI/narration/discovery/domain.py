from dataclasses import dataclass
from narration.domain import LocationContext, Place, Preferences

@dataclass(frozen=True)
class DiscoveryRequest:
    location: LocationContext
    preferences: Preferences

@dataclass(frozen=True)
class DiscoveryResult:
    places: tuple[Place, ...]
    observations: tuple[dict, ...] = ()
    cache_hit: bool = False
