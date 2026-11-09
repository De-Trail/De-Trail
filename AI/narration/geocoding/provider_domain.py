from typing import Literal
from pydantic import BaseModel,ConfigDict,Field

class _KnowledgeModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

class LocationContext(_KnowledgeModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    street: str = ""
    neighbourhood: str = ""
    district: str = ""
    city: str = ""
    region: str = ""
    country: str = ""

class GeocodedPlace(_KnowledgeModel):
    name: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    coordinate_source: str = Field(min_length=1)
    city: str = ""
    country: str = ""
    street: str = ""
    house_number: str = ""
    location_type: Literal["place", "address"] = "place"
    district: str = ""
    aliases: list[str] = Field(default_factory=list)
    external_ids: dict[str, str] = Field(default_factory=dict)
