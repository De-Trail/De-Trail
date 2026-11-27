from dataclasses import dataclass
import math

@dataclass(frozen=True)
class DiscoveryConfig:
    radius_m: int = 1200
    fetch_radius_m: int = 5000
    limit: int = 5
    max_catalog_rows: int = 100_000
    shortlist_size: int = 24
    max_per_category_family: int = 3
    timeout_s: float = 30
    cache_ttl_s: float = 1800
    cache_size: int = 64

    def __post_init__(self):
        if not all(math.isfinite(v) and v > 0 for v in self.__dict__.values()):
            raise ValueError('Discovery budgets must be positive and finite')
        if self.fetch_radius_m < self.radius_m:
            raise ValueError('Discovery fetch radius must cover the result radius')
        if self.limit > self.shortlist_size:
            raise ValueError('Discovery shortlist must fit the output limit')
