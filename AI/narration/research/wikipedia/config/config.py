from dataclasses import dataclass
import math


@dataclass(frozen=True)
class WikipediaResearchConfig:
    max_areas: int = 5
    max_articles: int = 3
    max_section_chars: int = 15_000
    max_excerpt_chars: int = 3000
    max_excerpts_per_article: int = 12
    max_requests: int = 12
    languages: tuple[str, ...] = ('pl','en')
    max_full_extract_chars: int = 15_000
    timeout_s: float = 12
    search_radius_m: float = 30000
    city_search_radius_m: float = 30000
    images_enabled: bool = True
    image_width_px: int = 960
    image_timeout_s: float = 8
    image_max_bytes: int = 5 * 1024 * 1024

    def __post_init__(self):
        if any(not math.isfinite(radius) or radius <= 0
               for radius in (self.search_radius_m, self.city_search_radius_m)):
            raise ValueError('Wikipedia search radii must be finite and positive')
        if (self.image_width_px <= 0 or self.image_max_bytes <= 0
                or not math.isfinite(self.image_timeout_s) or self.image_timeout_s <= 0):
            raise ValueError('Wikipedia image limits must be finite and positive')

WORKER_SCOPE = "Use only the supplied Wikipedia article text. Attach each fact to that article's area_id. Do not create POIs from mentions. selected_poi_ids must be empty."
