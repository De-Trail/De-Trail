from dataclasses import dataclass
from narration.domain import LocationContext, Place, Position, Preferences

@dataclass(frozen=True)
class DiscoveryRequest:
    location: LocationContext
    preferences: Preferences

@dataclass(frozen=True)
class DiscoveryCacheEntry:
    center: Position
    radius_m: float
    fetched_at: float
    fetch_seconds: float
    candidates: dict[str, dict]
    observations: tuple[dict, ...]


@dataclass(frozen=True)
class DiscoveryCacheInfo:
    center: Position
    radius_m: float
    age_s: float
    candidate_count: int
    in_radius_count: int
    fetch_seconds: float


@dataclass(frozen=True)
class DiscoveryResult:
    places: tuple[Place, ...]
    observations: tuple[dict, ...] = ()
    cache_hit: bool = False
    cache_info: DiscoveryCacheInfo | None = None
