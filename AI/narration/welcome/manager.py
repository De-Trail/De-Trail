"""Build a localized greeting from already resolved administrative context."""
from narration.welcome.config import WelcomeConfig
from narration.welcome.domain import WelcomeRequest, WelcomeResult


class WelcomeManager:
    def __init__(self, config: WelcomeConfig | None = None):
        self.config = config or WelcomeConfig()

    async def prepare(self, request: WelcomeRequest) -> WelcomeResult:
        language = request.language.strip().casefold().replace('_', '-').split('-')[0]
        if language in {'pl', 'polish', 'polski'}:
            language = 'pl'
        elif language in {'en', 'english'}:
            language = 'en'
        else:
            language = self.config.default_language
        place = (request.location.district or request.location.city).strip()
        if language == 'pl':
            template, fallback = self.config.polish_template, self.config.polish_fallback
        else:
            template, fallback = self.config.english_template, self.config.english_fallback
        return WelcomeResult(template.format(place_name=place) if place else fallback, place, language)
