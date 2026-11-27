"""Real PostgreSQL tests: set AI_TEST_DATABASE_URL to a disposable pgvector database."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from narration.models.encoder import EmbeddingDedupConfig

@pytest.fixture
def store():
    dsn=os.environ.get('AI_TEST_DATABASE_URL')
    if not dsn:
        pytest.skip('Set AI_TEST_DATABASE_URL for PostgreSQL integration tests')
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    from narration.storage.postgres import PostgresKnowledgeRepository
    class Encoder:
        model_name='integration-test'
        dimensions=384
        def encode_many(self,texts,*,batch_size):
            return [[1.0]+[0.0]*383 for _ in texts]
    schema='test_knowledge_'+uuid.uuid4().hex
    with psycopg.connect(dsn,autocommit=True) as conn:
        conn.execute('CREATE EXTENSION IF NOT EXISTS vector')
        conn.execute('CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public')
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    scoped=make_conninfo(dsn,options=f'-c search_path={schema},public')
    repo=None
    try:
        from narration.storage.migrate import upgrade_database
        upgrade_database(scoped)
        upgrade_database(scoped)
        repo=PostgresKnowledgeRepository(scoped,fact_encoder=Encoder(),dedup_config=EmbeddingDedupConfig(similarity_threshold=.8))
        yield repo
    finally:
        if repo: repo.close()
        with psycopg.connect(dsn,autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))

def setup(store):
    area=store.upsert_area(kind='city',name='Test',parent_id=None)
    source=store.upsert_source(url='https://example.org',title='Source',provider='test',evidence_text='Original evidence')
    return area,source

def test_merge_replay_versions_and_parallel_writers(store):
    area,source=setup(store)
    def write(content):
        return store.add_fact(subject_id=area,content=content,topic='history',subtopic='',source_ids=[source],worker='test',context=f'Context for {content}')
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(write,['First historical assertion.','Another wording of the assertion.']))
    assert len({r[0] for r in results})==1
    assert sum(r[1] for r in results)==1
    assert len(store.diagnostics()['fact_observations'])==2
    assert not write('First historical assertion.')[1]
    store.upsert_source(url='https://example.org',title='Source',provider='test',evidence_text='Updated evidence',replace_content=True)
    write('First historical assertion.')
    assert len(store.diagnostics()['source_versions'])==2
    assert len(store.diagnostics()['fact_sources'])==2
    assert len(store.search_facts(subject_id=area,tag='history'))==1
    assert len(store.snapshot()['facts'])==1
    assert len(next(iter(store.snapshot()['facts'].values()))['contexts'])==2
    assert all(row['data']['context'] for row in store.diagnostics()['fact_observations'])

def test_excerpt_refresh_is_transactional_and_unembedded(store):
    area,source=setup(store)
    rows=[dict(order=0,content='Source paragraph',topic='history',tags=[],section_heading='History')]
    store.replace_source_excerpts(subject_id=area,source_id=source,excerpts=rows,worker='wiki')
    image = dict(image_url='http://localhost:9000/poi-images/test-area', author='Test author')
    store.save_area_image(source, area, image)
    assert store.get_area_image(area) == image
    child = store.upsert_area(kind='district', name='Image child', parent_id=area)
    assert store.get_area_image(child) == image
    with pytest.raises(ValueError):
        store.replace_source_excerpts(subject_id=area,source_id=source,excerpts=[dict(rows[0],order=4)],worker='wiki')
    assert store.has_active_source_excerpts(subject_id=area,source_id=source)
    assert len(store.source_excerpts(area))==1
    assert store.source_excerpts(area)[0]['embedding'] is None
    store.replace_source_excerpts(subject_id=area,source_id=source,excerpts=[],worker='wiki')
    assert not store.has_active_source_excerpts(subject_id=area,source_id=source)


def test_postgis_radius_order_and_index(store):
    area, _ = setup(store)
    for name, meters in [('outside', 101), ('edge', 99), ('nearest', 20)]:
        with store._transaction() as conn:
            row = conn.execute("""SELECT ST_Y(p::geometry) AS lat, ST_X(p::geometry) AS lon
                FROM (SELECT ST_Project(ST_SetSRID(ST_MakePoint(17.04,51.11),4326)::geography,
                    %s,0) AS p) q""", (meters,)).fetchone()
        store.upsert_place(overture_id=name,name=name,area_id=area,lat=row['lat'],
                           lon=row['lon'],category='museum',aliases=[])
    rows = store.nearby_places(lat=51.11,lon=17.04,radius_m=100)
    assert [r['data']['name'] for r in rows] == ['nearest', 'edge']
    assert rows[0]['distance_m'] == pytest.approx(20,abs=.01)
    with store._transaction() as conn:
        conn.execute('SET LOCAL enable_seqscan=off')
        plan = conn.execute("""EXPLAIN SELECT place_id FROM places
            WHERE ST_DWithin(location,ST_SetSRID(ST_MakePoint(17.04,51.11),4326)::geography,100)""").fetchall()
    assert 'places_location_gist' in str(plan)


def test_inactive_facts_do_not_consume_search_limit_or_merge(store):
    area, source = setup(store)
    def write(content):
        return store.add_fact(subject_id=area,content=content,topic='history',subtopic='',
                              source_ids=[source],worker='test')
    old, _ = write('Old claim')
    with store._transaction() as conn:
        conn.execute("UPDATE facts SET data=jsonb_set(data,'{active}','false') WHERE fact_id=%s", (old,))
    current, created = write('New claim')
    assert created and current != old
    rows = store.search_facts(subject_id=area,vector=[1.0]+[0.0]*383,limit=1)
    assert [r['fact_id'] for r in rows] == [current]
    assert store.search_facts(subject_id=area,excluded_fact_ids=[current]) == []


def test_postgres_research_to_narration_and_reopen(store):
    import asyncio
    from dataclasses import replace
    from narration import NarrationManager, Position, Preferences
    from narration.config import NarrationConfig
    from narration.domain import LocationContext
    from narration.research import ResearchManager
    from narration.research.wikipedia import WikipediaResearchManager
    from narration.research.workers import WikimediaIngestionWorker
    from narration.research.config import IngestionLimits
    from narration.tests.test_pipeline import Client
    from narration.tests.test_research_regression import FakeWiki, WikiModel
    from narration.storage.manager import StorageManager

    async def run():
        config = NarrationConfig(research_enabled=True)
        config = replace(config,welcome=replace(config.welcome,enabled=False))
        manager = NarrationManager.build(config,database_url=store.pool.conninfo,
            encoder=store.fact_encoder,client_factory=Client,
            resolver=lambda p: LocationContext(p,country='Poland',city='Wrocław',neighbourhood='Nadodrze'))
        worker = WikipediaResearchManager(lambda: WikimediaIngestionWorker(
            FakeWiki(),WikiModel(),manager.storage.research_writer(),IngestionLimits()))
        manager.research = ResearchManager(manager.storage,manager.models,workers=(worker,))
        try:
            session = await manager.start_session(Preferences('history'))
            await manager.update_position(session.session_id,Position(51,17))
            item = await manager.next_narration(session.session_id,timeout_s=10)
            assert item is not None, manager.diagnostics(session.session_id)
            await manager.acknowledge(session.session_id,item.narration_id)
            await manager.wait_for_preparation(session.session_id)
            snapshot = await manager.knowledge_snapshot()
            kinds = {f['kind'] for f in snapshot['facts'].values()}
            assert kinds == {'atomic_fact','source_excerpt'}
            assert item.fact_id in manager.diagnostics(session.session_id)['used_fact_ids']
            assert not any(e['event']=='research_failed' for e in manager.diagnostics(session.session_id)['events'])
        finally:
            await manager.close()
        reopened = StorageManager(store.fact_encoder,database_url=store.pool.conninfo)
        try:
            await reopened.open()
            assert set((await reopened.snapshot())['facts']) == set(snapshot['facts'])
        finally:
            await reopened.close()
    asyncio.run(run())
