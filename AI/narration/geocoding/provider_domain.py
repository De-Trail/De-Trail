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

