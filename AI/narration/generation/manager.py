"""Generate one self-contained fragment and keep full request/response diagnostics."""
import asyncio
from narration.models.steps import ModelsStep
import uuid
from collections import deque
from dataclasses import asdict, replace
from narration.domain import Narration
from narration.generation.config import GenerationConfig
from narration.generation.client import NarrationGenerator

class GenerationManager:

    def __init__(self, models: ModelsStep, config=None):
        self.models = models
        self.config = config or GenerationConfig()
        self.calls = deque(maxlen=1000)

    async def generate(self, request):
        c = replace(self.config, language=request.preferences.language)
        def factory():
            # The narration budget is for JSON output rather than a reasoning trace.
            return self.models.sync_client(
                model=self.models.config.narration_model,
                max_tokens=c.max_tokens,
                timeout_s=c.timeout_s,
                temperature=c.temperature,
                enable_thinking=False,
            )

        generator = NarrationGenerator(factory, c)
        contexts = []
        remaining = c.context_chars
        for context in request.fact.contexts:
            if remaining <= 0:
                break
            text = context.text[:remaining]
            contexts.append(text)
            remaining -= len(text)
        fact = asdict(request.fact)
        fact['kind'] = request.fact.kind.value
        try:
            text = await asyncio.to_thread(generator.generate, fact, subject_name=request.subject_name, preferences=request.preferences.description, contexts=contexts, previous=request.previous_completed.text if request.previous_completed else '', used_fact_ids=request.used_fact_ids, currently_playing=asdict(request.currently_playing) if request.currently_playing else None)
            return Narration(uuid.uuid4().hex, request.fact.fact_id, request.fact.subject_id, request.lane, text)
        finally:
            for call in generator.calls:
                call['session_id'] = request.session_id
            self.calls.extend(generator.calls)
