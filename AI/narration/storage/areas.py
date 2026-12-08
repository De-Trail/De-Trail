"""Administrative hierarchy creation through the repository contract."""
from narration.storage.steps import KnowledgeRepository
from narration.geocoding.provider_domain import LocationContext

def ensure_area_chain(repository: KnowledgeRepository, location: LocationContext) -> dict[str, str]:
    """Create available administrative levels; district is scoped by its city."""
    names = (("country", location.country), ("region", location.region),
             ("city", location.city), ("district", location.district),
             ("neighbourhood", location.neighbourhood))
    result: dict[str, str] = {}
    parent: str | None = None
    for kind, name in names:
        if not name or (kind in {"district", "neighbourhood"} and "city" not in result):
            continue
        parent = repository.upsert_area(kind=kind, name=name, parent_id=parent)
        result[kind] = parent
    return result
