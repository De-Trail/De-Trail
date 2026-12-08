"""Strict boundary mapping; preference values are open-ended, not a catalog."""
from narration.domain import Position, Preferences
from workers.redis_narration.domain import MappedRequest
from workers.redis_narration.messages import LocationEvent
from workers.redis_narration.config import IntegrationConfig

class InputMapper:
    def __init__(self, config=None):
        self.config = config or IntegrationConfig()

    def map(self, payload, preferences=None, settings=None):
        event = LocationEvent.model_validate(payload)
        preferences, settings = preferences or {}, settings or {}
        interests = preferences.get('interests') or []
        if not isinstance(interests, list) or any(not isinstance(v,str) for v in interests):
            raise ValueError('interests must be a list of strings')
        values = tuple(dict.fromkeys(v.strip() for v in interests if v.strip()))
        description = ', '.join(v.replace('_', ' ') for v in values) or self.config.default_preferences
        language = settings.get('language') or self.config.default_language
        if not isinstance(language, str) or not language.strip():
            raise ValueError('language must be a nonempty string')
        return MappedRequest(event.session_id, Position(event.lat, event.lng),
            Preferences(description, values, language.strip()),
            True if event.is_narration is None else event.is_narration)
