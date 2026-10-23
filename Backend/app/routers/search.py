from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
import httpx

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.models.models import User

router = APIRouter(prefix="/search", tags=["search"])

PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_FIELD_MASK = "places.displayName,places.formattedAddress,places.location"


class PlaceResult(BaseModel):
    name: str
    lat: float
    lng: float
    description: str | None


@router.get("", response_model=list[PlaceResult])
async def search_places(
    q: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
):
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": settings.GOOGLE_PLACES_API_KEY,
        "X-Goog-FieldMask": PLACES_FIELD_MASK,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                PLACES_TEXT_SEARCH_URL, headers=headers, json={"textQuery": q}
            )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Places API unreachable")
    if resp.status_code != 200:
        status = resp.json().get("error", {}).get("status", resp.status_code)
        raise HTTPException(status_code=502, detail=f"Places API error: {status}")
    return [
        PlaceResult(
            name=p.get("displayName", {}).get("text", ""),
            lat=p["location"]["latitude"],
            lng=p["location"]["longitude"],
            description=p.get("formattedAddress"),
        )
        for p in resp.json().get("places", [])
        if "location" in p
    ]
