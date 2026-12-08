"""Single-process registry; Redis's external session ID never crosses users."""
import asyncio
import time
from dataclasses import dataclass, field

@dataclass
class IntegrationSession:
    external_id: str
    internal_id: str
    last_activity: float = field(default_factory=time.monotonic)
    missing_since: float | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

class SessionRegistry:
    def __init__(self, pipeline):
        self.pipeline = pipeline
        self.sessions = {}
        self.lock = asyncio.Lock()

    async def get(self, external_id, preferences):
        async with self.lock:
            if external_id not in self.sessions:
                session = await self.pipeline.start_session(preferences)
                self.sessions[external_id] = IntegrationSession(external_id, session.session_id)
            state = self.sessions[external_id]
            state.last_activity = time.monotonic()
            return state

    async def remove(self, external_id):
        async with self.lock:
            state = self.sessions.pop(external_id, None)
        if state:
            await self.pipeline.close_session(state.internal_id)
