from dataclasses import dataclass
import math

@dataclass(frozen=True)
class RetrievalConfig:
    poi_radius_m: float = 200
    candidate_limit: int = 20

    def __post_init__(self):
        if not math.isfinite(self.poi_radius_m) or self.poi_radius_m <= 0:
            raise ValueError('POI radius must be finite and positive')
        if not 1 <= self.candidate_limit <= 100:
            raise ValueError('Candidate limit must be 1..100')
