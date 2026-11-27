from dataclasses import dataclass, field


def worker_scope(max_selected):
    return f'First call discover_pois, then call select_pois with at most {max_selected} interesting catalog place IDs. Then search for evidence about them. Include place_id in each web_search call so per-place budgets can be enforced. A search hit with source_id and content is page evidence. A hit_id may be cited when its snippet supports the claim; call read_page for more detail. Return the same IDs in selected_poi_ids. Write facts only for selected catalog POIs, using exact place_ids. Overture gives identity and coordinates; web pages give factual content. Do not create POIs mentioned on pages and do not infer coordinates.'


@dataclass(frozen=True)
class PoiSelectionConfig:
    """Tourist-category selection; spatial bounds and output caps are resolved per request."""

    radius_m: int = 1_200
    max_shortlist_pois: int = 12
    max_selected_pois: int = 4
    max_per_category_family: int = 2
    reserved_medium_slots: int = 1
    # Official Overture taxonomy IDs, not fragments of category names.
    # The pinned hierarchy snapshot is overture_poi_taxonomy_2026-09-23.json.
    high_priority_families: tuple[str, ...] = (
        "museum", "historic_site", "monument", "bridge",
    )
    medium_priority_families: tuple[str, ...] = (
        "cultural_center", "theatre_venue", "library", "park", "garden",
    )
    lower_priority_families: tuple[str, ...] = (
        "art_gallery", "place_of_worship", "memorial_site", "street_art",
    )

    def __post_init__(self) -> None:
        numeric = (
            self.radius_m, self.max_shortlist_pois,
            self.max_selected_pois, self.max_per_category_family,
        )
        if any(value <= 0 for value in numeric):
            raise ValueError("POI research limits must be positive")
        if (self.max_shortlist_pois < self.max_selected_pois
                or not 0 <= self.reserved_medium_slots < self.max_selected_pois):
            raise ValueError("Invalid POI shortlist or tier reservation")
        families = (self.high_priority_families + self.medium_priority_families
                    + self.lower_priority_families)
        if not families or len(families) != len(set(families)):
            raise ValueError("POI category families must be unique and non-empty")

@dataclass(frozen=True)
class PoiWebConfig:
    max_searches_per_poi: int = 2
    max_results_per_search: int = 5
    max_extract_attempts_per_poi: int = 3
    max_documents_per_poi: int = 2
    max_document_chars: int = 5000
    max_total_document_chars: int = 30000

    def __post_init__(self):
        if any(value <= 0 for value in self.__dict__.values()):
            raise ValueError('POI web budgets must be positive')
        if self.max_documents_per_poi > self.max_extract_attempts_per_poi:
            raise ValueError('Document count cannot exceed extraction attempts')
        if self.max_document_chars > self.max_total_document_chars:
            raise ValueError('Document exceeds the total text budget')


@dataclass(frozen=True)
class PoiResearchConfig:
    selection: PoiSelectionConfig = field(default_factory=PoiSelectionConfig)
    web: PoiWebConfig = field(default_factory=PoiWebConfig)
    radius_m: int = 1200
    max_catalog_rows: int = 10000
    shortlist_size: int = 14
    max_selected: int = 8
    max_web_searches: int = 10
    max_web_pages: int = 7
    max_total_chars: int = 50000

