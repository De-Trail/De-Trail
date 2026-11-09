from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PoiResearchConfig:
    """Discovery and web budgets for one POI research batch."""

    radius_m: int = 1_200
    max_catalog_rows: int = 10_000
    max_shortlist_pois: int = 12
    max_selected_pois: int = 4
    max_per_category_family: int = 2
    reserved_medium_slots: int = 1
    max_searches_per_poi: int = 2
    max_results_per_search: int = 5
    max_extract_attempts_per_poi: int = 3
    max_documents_per_poi: int = 2
    max_document_chars: int = 5_000
    max_total_document_chars: int = 30_000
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
            self.radius_m, self.max_catalog_rows, self.max_shortlist_pois,
            self.max_selected_pois, self.max_per_category_family,
            self.max_searches_per_poi, self.max_results_per_search,
            self.max_extract_attempts_per_poi, self.max_documents_per_poi,
            self.max_document_chars, self.max_total_document_chars,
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
        if self.max_documents_per_poi > self.max_extract_attempts_per_poi:
            raise ValueError("Document count cannot exceed extraction attempts")
        if self.max_document_chars > self.max_total_document_chars:
            raise ValueError("One document exceeds the total text budget")
