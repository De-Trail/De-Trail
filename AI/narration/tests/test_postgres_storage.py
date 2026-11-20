"""Real PostgreSQL tests: set AI_TEST_DATABASE_URL to a disposable pgvector database."""
import os
import uuid
from pathlib import Path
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
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    scoped=make_conninfo(dsn,options=f'-c search_path={schema},public')
    repo=None
    try:
        with psycopg.connect(scoped) as conn:
            for statement in (Path(__file__).parents[1]/'storage/migrations/versions/0001_knowledge.sql').read_text().split(';'):
                if statement.strip(): conn.execute(statement)
            conn.execute((Path(__file__).parents[1]/'storage/migrations/versions/0002_fact_contexts.sql').read_text())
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
