"""Explicit transport mock, never a fallback for service failures."""
import uuid
from types import SimpleNamespace
from narration.domain import Session, Narration, NarrationDelivery, Place, Position, Lane

class MockPipeline:
    def __init__(self):
        self.sessions = {}

    async def start_session(self, preferences):
        session = Session(str(uuid.uuid4()), preferences)
        self.sessions[session.session_id] = dict(preferences=preferences, position=Position(51,17), delivery=None)
        return session

    async def update_preferences(self, session_id, preferences):
        self.sessions[session_id]['preferences'] = preferences

    async def update_position(self, session_id, position):
        self.sessions[session_id]['position'] = position

    async def discover_places(self, position, preferences=None):
        place = Place('mock','mock','Mock POI','mock-area',position,'museum')
        return SimpleNamespace(places=(place,), observations=(), cache_hit=False)

    async def reserve_next_narration(self, session_id, *, timeout_s=None):
        state = self.sessions[session_id]
        if state['delivery'] is None:
            place = (await self.discover_places(state['position'])).places[0]
            state['delivery'] = NarrationDelivery(Narration(str(uuid.uuid4()),str(uuid.uuid4()),
                place.place_id,Lane.POI,'[MOCK] Narration transport is connected.'), place)
        return state['delivery']

    async def confirm_delivery(self, session_id, narration_id):
        self.sessions[session_id]['delivery'] = None

    async def release_delivery(self, session_id, narration_id):
        pass

    async def close_session(self, session_id):
        self.sessions.pop(session_id,None)

    async def close(self):
        self.sessions.clear()
