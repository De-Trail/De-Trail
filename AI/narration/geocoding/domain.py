"""Internal reverse-geocoding values."""
from dataclasses import dataclass
from narration.domain import LocationContext

@dataclass(frozen=True)
class GeocodingResult:
    location: LocationContext
    provider: str
    cache_hit: bool = False
