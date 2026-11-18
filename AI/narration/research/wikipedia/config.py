from dataclasses import dataclass
import math

SCOPE_INSTRUCTIONS = 'Research neighbourhood, district, city, region, country in that order.'

@dataclass(frozen=True)
class WikipediaResearchConfig:
    max_areas: int = 5
    max_articles: int = 3
    max_section_chars: int = 10000
    max_excerpt_chars: int = 3000
    max_excerpts_per_article: int = 12
    timeout_s: float = 12
    search_radius_m: float = 30000
    city_search_radius_m: float = 30000

    def __post_init__(self):
        if any(not math.isfinite(radius) or radius <= 0
               for radius in (self.search_radius_m, self.city_search_radius_m)):
            raise ValueError('Wikipedia search radii must be finite and positive')

WORKER_SCOPE = "Use only the supplied Wikipedia article text. Attach each fact to that article's area_id. Do not create POIs from mentions. selected_poi_ids must be empty."
