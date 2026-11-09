"""Choose diverse POIs using exact Overture taxonomy IDs and hierarchy paths."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from narration.research.poi.selection_config import PoiResearchConfig


_TAXONOMY_PATH = (Path(__file__).parent /
                  "overture_poi_taxonomy_2026-09-23.json")


@lru_cache(maxsize=1)
def _official_hierarchies() -> dict[str, tuple[str, ...]]:
    payload = json.loads(_TAXONOMY_PATH.read_text(encoding="utf-8"))
    return {category: tuple(path)
            for category, path in payload["categories"].items()}


@dataclass(frozen=True)
class PoiSelection:
    selected_ids: list[str]
    shortlisted_ids: list[str]
    observations: list[dict]


def _category_family(row: dict, config: PoiResearchConfig) -> tuple[str, int]:
    primary = str(row.get("category") or "")
    supplied = row.get("taxonomy_hierarchy") or []
    hierarchy = tuple(supplied) if isinstance(supplied, (list, tuple)) else ()
    if not hierarchy or hierarchy[-1] != primary:
        hierarchy = _official_hierarchies().get(primary, ())
    if not hierarchy:
        return "", 0
    for tier, families in (
        (3, config.high_priority_families),
        (2, config.medium_priority_families),
        (1, config.lower_priority_families),
    ):
        for family in families:
            if family in hierarchy:
                return family, tier
    return "", 0


def _take_diverse(pool: list[dict], limit: int, picked: list[dict],
                  max_per_family: int) -> None:
    """First take unseen families, then fill remaining slots within the quota."""
    chosen = {row["overture_id"] for row in picked}
    counts = Counter(row["category_family"] for row in picked)
    for prefer_new_family in (True, False):
        for row in pool:
            if len(picked) >= limit:
                return
            family = row["category_family"]
            if (row["overture_id"] in chosen
                    or counts[family] >= max_per_family
                    or (prefer_new_family and counts[family])):
                continue
            picked.append(row)
            chosen.add(row["overture_id"])
            counts[family] += 1


def select_poi_observations(
    observations: list[dict], config: PoiResearchConfig,
) -> PoiSelection:
    """Re-rank catalog diagnostics without web or model calls.

    The same function is used by the worker and for replay of a saved notebook run.
    Unknown categories remain visible but are not selected automatically.
    """
    rows = [dict(row) for row in observations]
    eligible: list[dict] = []
    for row in rows:
        identifier = row.get("overture_id")
        name = row.get("name")
        distance = row.get("distance_m")
        if row.get("status") == "rejected" and row.get("reason") in {
            "duplicate_overture_id", "missing_id_name_or_point",
        }:
            continue
        if not identifier or not name or not isinstance(distance, (int, float)):
            row.update(status="rejected", reason="missing_id_name_or_point")
            continue
        if distance > config.radius_m:
            row.update(status="rejected", reason="outside_radius")
            continue
        family, tier = _category_family(row, config)
        row["category_family"] = family
        row["category_tier"] = tier
        row["score"] = tier * 100 + max(
            0, 10 - int(distance / max(1, config.radius_m / 10))
        ) if tier else 0
        if not tier:
            row.update(status="not_selected", reason="category_not_in_tourist_families")
            continue
        row.update(status="not_selected", reason="shortlist_limit")
        eligible.append(row)

    eligible.sort(key=lambda row: (
        -row["category_tier"], row["distance_m"], row["name"], row["overture_id"],
    ))
    shortlist: list[dict] = []
    family_counts: Counter[str] = Counter()
    for row in eligible:
        family = row["category_family"]
        if family_counts[family] >= config.max_per_category_family:
            row["reason"] = "category_family_limit"
            continue
        if len(shortlist) >= config.max_shortlist_pois:
            continue
        shortlist.append(row)
        family_counts[family] += 1
        row.update(status="shortlisted", reason="batch_limit")

    picked: list[dict] = []
    reserved = min(config.reserved_medium_slots, config.max_selected_pois)
    primary_limit = config.max_selected_pois - reserved
    _take_diverse([row for row in shortlist if row["category_tier"] == 3],
                  primary_limit, picked, config.max_per_category_family)
    secondary = [row for row in shortlist if row["category_tier"] == 2]
    if not secondary:
        secondary = [row for row in shortlist if row["category_tier"] == 1]
    _take_diverse(secondary, min(config.max_selected_pois, len(picked) + reserved),
                  picked, config.max_per_category_family)
    _take_diverse(shortlist, config.max_selected_pois, picked,
                  config.max_per_category_family)
    for row in picked:
        row.update(status="selected", reason="")
    return PoiSelection(
        selected_ids=[row["overture_id"] for row in picked],
        shortlisted_ids=[row["overture_id"] for row in shortlist],
        observations=rows,
    )
