"""Bounded Overture normalization shared by research and planner discovery."""
from narration.research.poi.geometry import _common_names, _point_from_wkb
from narration.geocoding.distance import _distance_m

def collect_candidates(catalog, location, *, radius_m, max_rows):
    observations: list[dict] = []
    candidates: dict[str, dict] = {}
    seen: set[str] = set()
    for index, row in enumerate(catalog.iter_rows(location, radius_m=radius_m)):
        if index >= max_rows:
            raise ValueError("Overture catalog row budget exhausted")
        identifier = str(row.get("id") or "").strip()
        names = row.get("names") or {}
        name = names.get("primary") if isinstance(names, dict) else None
        point = _point_from_wkb(row.get("geometry"))
        taxonomy = row.get("taxonomy") or {}
        category = str((taxonomy.get("primary") if isinstance(taxonomy, dict) else None)
                       or row.get("basic_category") or "")
        observation = {"overture_id": identifier, "name": name or "",
                       "category": category,
                       "basic_category": row.get("basic_category") or "",
                       "taxonomy_hierarchy": (taxonomy.get("hierarchy") or []
                                              if isinstance(taxonomy, dict) else []),
                       "status": "rejected", "reason": ""}
        if not identifier or not isinstance(name, str) or not name.strip() or point is None:
            observation["reason"] = "missing_id_name_or_point"
        elif identifier in seen:
            observation["reason"] = "duplicate_overture_id"
        else:
            seen.add(identifier)
            distance = _distance_m(location.lat, location.lon, *point)
            observation["distance_m"] = round(distance, 1)
            if distance > radius_m:
                observation["reason"] = "outside_radius"
            else:
                address = next((part for part in row.get("addresses") or []
                                if isinstance(part, dict)), {})
                candidates[identifier] = {
                    "place_id": f"place:overture:{identifier}", "overture_id": identifier,
                    "name": name.strip(), "aliases": _common_names(names.get("common")),
                    "lat": point[0], "lon": point[1], "category": category,
                    "address": str(address.get("freeform") or ""),
                    "website": next((str(url) for url in row.get("websites") or []
                                     if isinstance(url, str) and url.startswith("http")), ""),
                    "distance_m": round(distance, 1),
                }
                observation.update(status="eligible", reason="")
        observations.append(observation)
    return candidates, observations
