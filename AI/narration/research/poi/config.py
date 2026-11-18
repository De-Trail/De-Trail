from dataclasses import dataclass

SCOPE_INSTRUCTIONS = """Discover nearby Overture POIs, select tourist-relevant objects,
and research them through web tools. Use only selected Overture IDs for place facts."""

@dataclass(frozen=True)
class PoiResearchConfig:
    radius_m: int = 1200
    max_catalog_rows: int = 10000
    shortlist_size: int = 14
    max_selected: int = 8
    max_web_searches: int = 10
    max_web_pages: int = 7
    max_total_chars: int = 50000

def worker_scope(max_selected):
    return f'First call discover_pois, then call select_pois with at most {max_selected} interesting catalog place IDs. Then search for evidence about them. A search hit with source_id and content is page evidence. A hit_id may be cited when its snippet supports the claim; call read_page for more detail. Return the same IDs in selected_poi_ids. Write facts only for selected catalog POIs, using exact place_ids. Overture gives identity and coordinates; web pages give factual content. Do not create POIs mentioned on pages and do not infer coordinates.'
