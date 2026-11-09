from dataclasses import dataclass

@dataclass(frozen=True)
class AreaSearchQuery:
    area_id: str
    name: str
    city: str
    country: str
