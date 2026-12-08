"""Scoped material reads and cached semantic preference ranking."""
from collections import OrderedDict
from narration.storage.steps import StorageStep
from narration.models.steps import ModelsStep
from narration.domain import Lane
from narration.storage.domain import FactQuery
from narration.retrieval.domain import RankedFact, SelectionResult
from narration.retrieval.config import RetrievalConfig
from narration.models.encoder import cosine_similarity, normalized_vector
from narration.models.domain import Embedding

class RetrievalManager:

    def __init__(self, storage: StorageStep, models: ModelsStep, config=None):
        self.storage = storage
        self.models = models
        self.config = config or RetrievalConfig()
        self._vectors = OrderedDict()
        self.rankings = []

    async def _encode(self, text):
        if text not in self._vectors:
            result = (await self.models.encode((text,)))[0]
            self._vectors[text] = normalized_vector(list(result.values), len(result.values))
            while len(self._vectors) > 4096:
                self._vectors.popitem(last=False)
        self._vectors.move_to_end(text)
        return self._vectors[text]

    async def select_next(self, request):
        if request.lane == Lane.POI:
            places = await self.storage.nearby_places(request.location.position, self.config.poi_radius_m)
            if not places:
                return SelectionResult(None, '')
            subjects = (places[0].place_id,)
            name = places[0].name
        else:
            areas = await self.storage.resolve_areas(request.location)
            subjects = tuple(reversed(tuple(areas.values())))
            name = request.location.city or request.location.country
        pref = await self._encode(request.preferences.description or ', '.join(request.preferences.tags) or 'local history, culture and architecture')
        ranked = []
        for depth, subject in enumerate(subjects):
            facts = await self.storage.find_facts(FactQuery((subject,), request.excluded_fact_ids,
                Embedding(self.models.model_name,tuple(pref)),limit=self.config.candidate_limit))
            if not facts:
                any_facts = await self.storage.find_facts(FactQuery((subject,), limit=1))
                if not any_facts:
                    facts = tuple((f for f in await self.storage.source_excerpts((subject,)) if f.fact_id not in request.excluded_fact_ids))
            for fact in facts:
                vector = normalized_vector(list(fact.embedding), len(pref)) if fact.embedding and fact.embedding_model == self.models.model_name else await self._encode(fact.content)
                similarity = cosine_similarity(pref, vector)
                tag_match = False  # Tags are metadata, never an exact-match ranking bonus.
                score = similarity
                ranked.append((depth, RankedFact(fact, similarity, tag_match, score)))
        ranked.sort(key=lambda item: (item[0], -item[1].score, item[1].fact.fact_id))
        rows = tuple((r for _, r in ranked))
        self.rankings.append(dict(lane=request.lane.value, subjects=subjects, candidates=rows))
        return SelectionResult(rows[0].fact if rows else None, name, rows)
