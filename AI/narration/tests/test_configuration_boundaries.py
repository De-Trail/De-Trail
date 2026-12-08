"""Configuration reaches providers; independent storage and stage boundaries stay intact."""
import ast
import asyncio
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from narration.research.config import ResearchConfig, IngestionLimits
from narration.research.manager import ResearchManager
from narration.research.poi.config import PoiWebConfig
from narration.research.web.domain import WebSearchHit
from narration.research.workers import _WebTools
from narration.research.agent import IngestionRun

ROOT = Path(__file__).resolve().parents[2]


def test_stage_settings_reach_wikipedia_and_web_clients():
    config = ResearchConfig()
    config = replace(config,
        wikipedia=replace(config.wikipedia,timeout_s=3,max_requests=4,max_full_extract_chars=4321),
        area=replace(config.area,excluded_domains=('example.org',)),
        web=replace(config.web,timeout_s=5,max_requests=6,max_results=3,max_page_chars=1234),
        poi=replace(config.poi,web=replace(config.poi.web,max_results_per_search=2,max_document_chars=321)))
    models = SimpleNamespace(sync_client=lambda **kwargs: object())
    storage = SimpleNamespace(research_writer=lambda: object())
    research = ResearchManager(storage,models,config,web_api_key='test')
    wiki,area,poi = [manager.worker_factory() for manager in research._workers()]
    try:
        assert (wiki.provider.timeout_seconds,wiki.provider.max_requests,wiki.provider.max_full_extract_chars) == (3,4,4321)
        assert area.client.config.exclude_domains == ('example.org',)
        assert (area.client.timeout_seconds,area.client.max_requests) == (5,6)
        assert (area.client.config.max_results,area.client.config.max_extract_chars) == (3,1234)
        assert area.area_config.excluded_domains == ('example.org',)
        assert (poi.client.config.max_results,poi.client.config.max_extract_chars) == (2,321)
        assert poi.limits.poi_max_total_chars <= config.poi.web.max_total_document_chars
    finally:
        wiki.provider.session.close()
        area.client.session.close()
        poi.client.session.close()


def test_configured_poi_budgets_limit_actual_searches_and_inline_pages():
    class Client:
        calls = 0
        def search(self,query,*,max_results):
            self.calls += 1
            assert max_results == 2
            return [WebSearchHit(str(i),f'https://example.org/{i}','Snippet',query,raw_content='x'*200)
                    for i in range(2)]
    client = Client()
    repository = SimpleNamespace(upsert_source=lambda **kwargs: None)
    limits = replace(IngestionLimits(),web_max_results_per_search=2,web_max_page_chars=64)
    budget = PoiWebConfig(max_searches_per_poi=1,max_documents_per_poi=1,
                          max_extract_attempts_per_poi=1,max_document_chars=64)
    tools = _WebTools(client,'test',limits,IngestionRun('test'),repository,
                      poi_config=budget,poi_subjects=['one','two'])
    first = tools.call('web_search',dict(query='museum',place_id='one'))
    assert len(first['hits'][0]['content']) == 64
    assert 'content' not in first['hits'][1]
    with pytest.raises(ValueError,match='POI search budget'):
        tools.call('web_search',dict(query='museum',place_id='one'))
    with pytest.raises(ValueError,match='POI page budget'):
        tools.call('read_page',dict(hit_id=first['hits'][1]['hit_id'],place_id='one'))
    tools.call('web_search',dict(query='park',place_id='two'))
    assert client.calls == 2


def test_architecture_keeps_configs_and_storage_adapters_separate():
    for path in ROOT.rglob('*.py'):
        if any(part in ('tests','output','data','__pycache__') for part in path.parts):
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node,ast.ClassDef) and node.name.endswith('Config'):
                assert path.name == 'config.py' and path.parent.name == 'config', path
    for name in ('postgres.py','migrate.py','identity.py','areas.py','steps.py'):
        tree = ast.parse((ROOT/'narration/storage'/name).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom):
                assert node.module not in ('narration.storage.json','narration.storage.canonical_json')
    assert not (ROOT/'narration/storage/import_json.py').exists()
    from narration.manager import NarrationManager
    from narration.storage.manager import StorageManager
    assert not hasattr(NarrationManager,'import_knowledge')
    assert not hasattr(StorageManager,'import_json')
    for path in (ROOT/'narration/diagnostics').glob('*.ipynb'):
        book = json.loads(path.read_text(encoding='utf-8'))
        for cell in book['cells']:
            if cell['cell_type'] == 'code':
                source = ''.join(cell['source'])
                assert 'import_knowledge' not in source and 'SEED_JSON' not in source
                ast.parse(source)


def test_json_starts_without_postgres_libraries_and_model_dimensions_fail_early(tmp_path,monkeypatch):
    import builtins
    from narration.storage.manager import StorageManager
    from narration.storage.config import StorageConfig
    from narration.tests.test_pipeline import Encoder
    from narration.diagnostics.demo import seed_demo
    original = builtins.__import__
    def guarded(name,*args,**kwargs):
        if name.split('.')[0] in {'psycopg','psycopg_pool','pgvector','alembic','sqlalchemy'}:
            raise AssertionError('JSON must not initialize PostgreSQL dependencies')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',guarded)
    async def run():
        config = StorageConfig(backend='json')
        config = replace(config,json=replace(config.json,path=str(tmp_path/'knowledge.json')))
        storage = StorageManager(Encoder(),config)
        try:
            await seed_demo(storage,51,17,'Poland','Region','City')
            assert (await storage.snapshot())['facts']
        finally:
            await storage.close()
        incompatible = StorageManager(Encoder(),replace(StorageConfig(),postgres=replace(
            StorageConfig().postgres,embedding_dimensions=768)),database_url='unused')
        with pytest.raises(ValueError,match='Encoder dimensions'):
            await incompatible.open()
    asyncio.run(run())
