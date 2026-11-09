from dataclasses import dataclass

SCOPE_INSTRUCTIONS = 'Research neighbourhood, district, city, region, country in that order.'

@dataclass(frozen=True)
class WikipediaResearchConfig:
    max_areas: int = 5
    max_articles: int = 3
    max_section_chars: int = 8000
    max_excerpt_chars: int = 1000
    max_excerpts_per_article: int = 12
    timeout_s: float = 12

WORKER_SCOPE = "Use only the supplied Wikipedia article text. Attach each fact to that article's area_id. Do not create POIs from mentions. selected_poi_ids must be empty."
