"""Storage entry point for research writers and narration readers."""
import asyncio
import logging
from narration.models.steps import ModelsStep
from narration.domain import Fact, FactContext, FactKind, Place, Position
from narration.storage.config import StorageConfig

def to_fact(r):
    return Fact(r['fact_id'], r['subject_id'], r['content'], r['topic'], r.get('subtopic', ''), tuple(r.get('tags', [])), tuple((FactContext(c['text'], c.get('observation_id')) for c in r.get('contexts', []))), FactKind(r.get('kind', 'atomic_fact')), tuple(r.get('source_ids', [])), tuple(r.get('embedding') or ()), r.get('embedding_model', ''))

class StorageManager:

    def __init__(self, models: ModelsStep, config=None, *, database_url='', repository=None):
        self.models = models
        self.config = config or StorageConfig()
        self.database_url = database_url
        self._repository = repository
        self._lock = asyncio.Lock()

    async def open(self):
        async with self._lock:
            if self._repository is not None:
                return

            def create():
                from narration.models.config import EmbeddingDedupConfig
                cfg = EmbeddingDedupConfig(similarity_threshold=self.config.similarity_threshold)
                if self.config.backend == 'json':
                    from narration.storage.canonical_json import CanonicalJsonRepository
                    return CanonicalJsonRepository(self.config.json.path, fact_encoder=self.models, dedup_config=cfg)
                if self.models.dimensions != self.config.postgres.embedding_dimensions:
                    raise ValueError('Encoder dimensions do not match PostgreSQL configuration')
                if not self.database_url:
                    raise ValueError('PostgreSQL DSN is required')
                from narration.storage.migrate import upgrade_database
                from narration.storage.postgres import PostgresKnowledgeRepository
                upgrade_database(self.database_url, connect_timeout_s=self.config.postgres.connect_timeout_s,
                                 lock_timeout_s=self.config.postgres.lock_timeout_s,
                                 migration_lock_id=self.config.postgres.migration_lock_id)
                return PostgresKnowledgeRepository(self.database_url, fact_encoder=self.models, dedup_config=cfg, embedding_dimensions=self.config.postgres.embedding_dimensions, schema_revision=self.config.postgres.schema_revision, pool_size=self.config.postgres.pool_size, connect_timeout_s=self.config.postgres.connect_timeout_s, statement_timeout_s=self.config.postgres.statement_timeout_s, lock_timeout_s=self.config.postgres.lock_timeout_s)
            self._repository = await asyncio.to_thread(create)

    def research_writer(self):
        """Synchronous writer used only inside a bounded research thread."""
        if self._repository is None:
            raise RuntimeError('Storage not open')
        return self._repository

    async def snapshot(self):
        return await asyncio.to_thread(self.research_writer().snapshot)


    async def save_research(self, result):
        if getattr(result, 'stored', False):
            return ()
        from narration.storage.domain import FactWriteResult, WriteStatus

        def save():
            repo = self.research_writer()
            out = []
            subject_ids = {}
            for a in result.areas:
                subject_ids[a.area_id] = repo.upsert_area(kind=a.kind, name=a.name, parent_id=subject_ids.get(a.parent_id, a.parent_id))
            for p in result.places:
                subject_ids[p.place_id] = repo.upsert_place(overture_id=p.overture_id, name=p.name, area_id=subject_ids.get(p.area_id, p.area_id), lat=p.position.lat, lon=p.position.lon, category=p.category, aliases=list(p.aliases))
            source_ids = {}
            for s in result.sources:
                source_ids[s.source_id] = repo.upsert_source(url=s.url, title=s.title, provider=s.provider, evidence_text=s.evidence_text, evidence_kind=s.evidence_kind)
            from collections import defaultdict
            groups = defaultdict(list)
            for excerpt in result.excerpts:
                groups[excerpt.subject_id, excerpt.source_id].append(excerpt)
            for (subject, source), rows in groups.items():
                rows.sort(key=lambda r: r.section_order)
                repo.replace_source_excerpts(subject_id=subject_ids.get(subject, subject), source_id=source_ids.get(source, source), worker=result.worker, excerpts=[dict(order=i, content=r.content, topic=r.topic, section_heading=r.section_heading, tags=[r.topic]) for i, r in enumerate(rows)])
            for f in result.facts:
                fid, created = repo.add_fact(subject_id=subject_ids.get(f.subject_id, f.subject_id), content=f.content, topic=f.topic, subtopic=f.subtopic, source_ids=[source_ids.get(s, s) for s in f.source_ids], worker=result.worker, tags=list(f.tags), context=f.context)
                e = repo.dedup_events[-1]
                out.append(FactWriteResult(to_fact(repo.snapshot()['facts'][fid]), WriteStatus(e.get('status', 'created' if created else 'existing')), e.get('observation_id', fid), e.get('best_similarity')))
            return tuple(out)
        return await asyncio.to_thread(save)

    async def nearby_places(self, position, radius_m):
        repo = self.research_writer()

        def read():
            from narration.geocoding.distance import _distance_m
            if hasattr(repo, 'nearby_places'):
                rows = [r['data'] for r in repo.nearby_places(
                    lat=position.lat, lon=position.lon, radius_m=radius_m, limit=100)]
            else:
                rows = [r for r in repo.snapshot()['places'].values()
                        if _distance_m(position.lat,position.lon,r['lat'],r['lon']) <= radius_m]
                rows.sort(key=lambda r: (_distance_m(position.lat,position.lon,r['lat'],r['lon']),r['place_id']))
            return tuple(Place(r['place_id'],r['overture_id'],r['name'],r['area_id'],
                Position(r['lat'],r['lon']),r.get('category',''),tuple(r.get('aliases',[]))) for r in rows)
        return await asyncio.to_thread(read)

    def _area_image_url(self, area_id):
        try:
            image = self.research_writer().get_area_image(area_id)
            return image.get('image_url', '') if image else ''
        except Exception:
            logging.getLogger(__name__).warning('Area image lookup failed', exc_info=True)
            return ''

    async def get_area_image_url(self, area_id: str) -> str:
        if not area_id:
            return ''
        return await asyncio.to_thread(self._area_image_url, area_id)

    async def get_place(self, place_id):
        def read():
            repo = self.research_writer()
            row = repo.get_place(place_id) if hasattr(repo, 'get_place') else repo.snapshot()['places'].get(place_id)
            if row is None:
                return None
            return Place(row['place_id'], row['overture_id'], row['name'], row['area_id'],
                         Position(row['lat'], row['lon']), row.get('category', ''), tuple(row.get('aliases', [])),
                         image_url=self._area_image_url(row['area_id']))
        return await asyncio.to_thread(read)

    async def save_places(self, location, places):
        areas = await self.resolve_areas(location)
        if not areas:
            raise ValueError('No administrative area available for discovered places')
        area = areas.get('city') or next(reversed(areas.values()))
        def save():
            repo = self.research_writer()
            ids = [repo.upsert_place(overture_id=p.overture_id, name=p.name, area_id=area,
                    lat=p.position.lat, lon=p.position.lon, category=p.category, aliases=list(p.aliases)) for p in places]
            return ids
        ids = await asyncio.to_thread(save)
        return tuple([await self.get_place(identifier) for identifier in ids])

    async def find_facts(self, query):

        def read():
            repo = self.research_writer()
            rows = [r for sid in query.subject_ids for r in repo.search_facts(subject_id=sid, vector=list(query.preference_embedding.values) if query.preference_embedding else None, limit=query.limit,excluded_fact_ids=query.excluded_fact_ids)] if hasattr(repo, 'search_facts') else repo.snapshot()['facts'].values()
            facts=[to_fact(r) for r in rows if r['subject_id'] in query.subject_ids and r['fact_id'] not in query.excluded_fact_ids and not r.get('duplicate_of') and r.get('kind','atomic_fact')=='atomic_fact' and r.get('active',True)]
            if query.preference_embedding and not hasattr(repo,'search_facts'):
                from narration.models.encoder import normalized_vector,cosine_similarity
                vector=normalized_vector(list(query.preference_embedding.values),self.models.dimensions)
                def similarity(f):
                    values=list(f.embedding) if f.embedding and f.embedding_model==self.models.model_name else self.models.encode_many([f.content],batch_size=1)[0]
                    return cosine_similarity(vector,normalized_vector(values,self.models.dimensions))
                facts.sort(key=lambda f:(-similarity(f),f.fact_id))
            return tuple(facts[:query.limit])
        return await asyncio.to_thread(read)

    async def source_excerpts(self, subject_ids):

        def read():
            repo = self.research_writer()
            rows = [r for sid in subject_ids for r in repo.source_excerpts(sid)] if hasattr(repo, 'source_excerpts') else repo.snapshot()['facts'].values()
            return tuple((to_fact(r) for r in rows if r['subject_id'] in subject_ids and r.get('kind') == 'source_excerpt' and r.get('active', True)))
        return await asyncio.to_thread(read)

    async def resolve_areas(self, location):
        from narration.geocoding.provider_domain import LocationContext
        from narration.storage.areas import ensure_area_chain
        value = LocationContext(lat=location.position.lat, lon=location.position.lon, **{k: getattr(location, k) for k in ('country', 'region', 'city', 'district', 'neighbourhood')})
        return await asyncio.to_thread(ensure_area_chain, self.research_writer(), value)

    async def close(self):
        if self._repository is not None:
            close = getattr(self._repository, 'close', None)
            if close:
                await asyncio.to_thread(close)
            self._repository = None
