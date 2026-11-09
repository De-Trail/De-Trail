from dataclasses import dataclass

SCOPE_INSTRUCTIONS = """Research district and city stories using local sources.
Avoid Wikipedia. Do not create POIs from incidental mentions."""

@dataclass(frozen=True)
class AreaResearchConfig:
    max_searches: int = 3
    max_pages: int = 3
    max_total_chars: int = 15000
    excluded_domains: tuple[str, ...] = ('wikipedia.org',)

WORKER_SCOPE = 'Research the district first, then the city. Use web_search to find grounded local history, stories and architecture from local archives, museums, city institutions and independent local writing. Wikipedia is covered by the separate Wikimedia worker. A search hit with source_id and content provides page evidence. A hit_id may be cited when its snippet supports the claim; call read_page for more detail. Write only area facts. Never create or geolocate a POI from a web page. Do not assign a fact solely about an individual building to its district. Use only the supplied district/city area IDs. selected_poi_ids must be empty.'
