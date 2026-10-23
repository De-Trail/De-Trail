from app.services.tts.base import TTSProvider, TTSResult


class GoogleTTSProvider(TTSProvider):
    async def synthesize(
        self, text: str, language: str, speed: int, pitch: int, loudness: int
    ) -> TTSResult:
        raise NotImplementedError(
            "Google TTS provider not yet implemented. Set TTS_PROVIDER=edge."
        )
