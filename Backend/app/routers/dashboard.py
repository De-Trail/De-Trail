import json

from fastapi import APIRouter, Depends, WebSocket 
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.redis import get_redis
from app.services.dashboard_stream import handle_dashboard_ws

router = APIRouter(prefix="/route", tags=["dashboard"])


@router.websocket("/ws")
async def dashboard_ws(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
):
    await handle_dashboard_ws(websocket, db, redis)











