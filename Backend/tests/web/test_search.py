import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.main import app

_PLACES_RESPONSE = {
    "places": [
        {
            "displayName": {"text": "Rynek", "languageCode": "pl"},
            "formattedAddress": "Rynek, 50-438 Wrocław, Poland",
            "location": {"latitude": 51.1107, "longitude": 17.0324},
        }
    ]
}


async def _register(ac: AsyncClient) -> str:
    r = await ac.post(
        "/auth/register",
        json={
            "email": f"search_{uuid.uuid4()}@example.com",
            "password": "Testpass1",
            "name": "Test User",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.mark.asyncio
async def test_search_requires_bearer_token():
    async with LifespanManager(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            r = await ac.get("/search", params={"q": "Rynek"})
            assert r.status_code in (401, 403)

            r = await ac.get(
                "/search",
                params={"q": "Rynek"},
                headers={"Authorization": "Bearer nope"},
            )
            assert r.status_code == 401


@pytest.mark.asyncio
async def test_search_returns_places_for_authenticated_user():
    google_resp = MagicMock(status_code=200)
    google_resp.json.return_value = _PLACES_RESPONSE
    async with LifespanManager(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            token = await _register(ac)
            with patch(
                "app.routers.search.httpx.AsyncClient.post",
                new=AsyncMock(return_value=google_resp),
            ):
                r = await ac.get(
                    "/search",
                    params={"q": "Rynek"},
                    headers={"Authorization": f"Bearer {token}"},
                )

    assert r.status_code == 200
    assert r.json() == [
        {
            "name": "Rynek",
            "lat": 51.1107,
            "lng": 17.0324,
            "description": "Rynek, 50-438 Wrocław, Poland",
        }
    ]
