"""Startup configuration, dotenv precedence and healthcheck tests; no network."""
import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from config import AppConfig
from bootstrap import build_redis_narration_worker
from healthcheck import healthy
from workers.redis_narration.diagnostics import MemoryRedis
from workers.redis_narration.config import IntegrationConfig
from workers.redis_narration.manager import RedisNarrationManager


def test_live_start_requires_current_provider_keys_without_echoing_secrets(monkeypatch):
    monkeypatch.delenv('AI_API_KEY',raising=False)
    monkeypatch.delenv('TAVILY_API_KEY',raising=False)
    config=AppConfig(_env_file=None,ai_mock=False,ai_api_key='',tavily_api_key='')
    with pytest.raises(ValueError,match='AI_API_KEY, TAVILY_API_KEY'):
        config.validate_runtime()
    config=AppConfig(_env_file=None,ai_api_key='private-value',tavily_api_key='',ai_research_enabled=False,ai_storage_backend='json')
    config.validate_runtime()
    assert 'private-value' not in json.dumps(config.public_summary())


def test_mock_start_needs_no_keys_or_database():
    AppConfig(_env_file=None,ai_mock=True,ai_api_key='',tavily_api_key='',ai_database_url='',
              ai_storage_backend='postgres').validate_runtime()


def test_dotenv_redis_and_limits_are_used_by_bootstrap(tmp_path,monkeypatch):
    for key in ('REDIS_URL','AI_STREAM_KEY','AI_MAX_PENDING_REQUESTS','AI_PUBLISH_TIMEOUT_S'):
        monkeypatch.delenv(key,raising=False)
    path=tmp_path/'.env'
    path.write_text('REDIS_URL=redis://127.0.0.1:6399/2\nAI_STREAM_KEY=test:events\n'
                    'AI_MAX_PENDING_REQUESTS=17\nAI_PUBLISH_TIMEOUT_S=2\n',encoding='utf-8')
    config=AppConfig(_env_file=path,ai_mock=True)
    worker=build_redis_narration_worker(config,client=MemoryRedis())
    assert worker.config.redis_url=='redis://127.0.0.1:6399/2'
    assert worker.config.stream_key=='test:events'
    assert worker.manager.config.max_pending_requests==17
    assert worker.manager.config.publish_timeout_s==2


def test_invalid_postgres_configuration_fails_before_connecting():
    config=AppConfig(_env_file=None,ai_mock=False,ai_api_key='test',tavily_api_key='test',
                    ai_storage_backend='postgres',ai_database_url='')
    with pytest.raises(ValueError,match='AI_DATABASE_URL'):config.validate_runtime()
    config=AppConfig(_env_file=None,ai_mock=False,ai_api_key='test',tavily_api_key='test',
                    ai_storage_backend='postgres',ai_database_url='postgresql+asyncpg://host/db')
    with pytest.raises(ValueError,match='without .asyncpg'):config.validate_runtime()


def test_example_contains_provider_and_demo_settings():
    root=Path(__file__).resolve().parents[1]
    text=(root/'.env.example').read_text(encoding='utf-8')
    settings = dict(line.split('=', 1) for line in text.splitlines()
                    if '=' in line and not line.startswith('#'))
    assert settings == {
        'AI_API_KEY': '',
        'TAVILY_API_KEY': '',
        'AI_NARRATION_MODEL': 'gemma-4-26b-a4b-it',
        'AI_RESEARCH_MODEL': 'gemma-4-26b-a4b-it',
        'DEMO_REPLAY': 'false',
        'RECORD_DEMO': 'false',
        'DEMO_START_EXIT_M': '150',
        'DEMO_START_RETURN_M': '50',
    }


def test_heartbeat_written_by_reader_is_used_by_healthcheck(tmp_path):
    from dataclasses import replace
    from workers.redis_narration.redis_stream_worker import RedisStreamWorker
    from workers.redis_narration.config import RedisWorkerConfig
    path=tmp_path/'heartbeat.json'
    config=AppConfig(_env_file=None,ai_mock=True,ai_heartbeat_path=str(path))
    assert not healthy(config)
    stream=replace(RedisWorkerConfig(),heartbeat_path=str(path))
    worker=RedisStreamWorker(SimpleNamespace(client=MemoryRedis()),config=stream)
    worker._heartbeat()
    assert healthy(config)
    path.write_text(json.dumps({'timestamp':time.time()-60}),encoding='utf-8')
    assert not healthy(config)


def test_startup_opens_storage_and_warms_encoder_before_requests():
    async def run():
        pipeline=SimpleNamespace(storage=SimpleNamespace(open=AsyncMock()),
            models=SimpleNamespace(encode=AsyncMock(),dimensions=384),
            config=SimpleNamespace(models=SimpleNamespace(embedding_dimensions=384)))
        manager=RedisNarrationManager(pipeline,MemoryRedis(),
            config=IntegrationConfig(warm_encoder_on_start=True))
        await manager.open()
        pipeline.storage.open.assert_awaited_once()
        pipeline.models.encode.assert_awaited_once()
    asyncio.run(run())


def test_check_config_does_not_start_worker_or_print_credentials(monkeypatch,capsys):
    import main
    config=AppConfig(_env_file=None,ai_mock=False,ai_api_key='secret-one',tavily_api_key='secret-two',ai_database_password='database-secret')
    monkeypatch.setattr(main,'AppConfig',lambda:config)
    monkeypatch.setattr('sys.argv',['main.py','--check-config'])
    def forbidden(*args,**kwargs):raise AssertionError('Worker must not start')
    monkeypatch.setattr(main,'build_redis_narration_worker',forbidden)
    main.main()
    output=capsys.readouterr().out
    assert 'Configuration valid' in output
    assert 'secret-one' not in output and 'secret-two' not in output


@pytest.mark.parametrize('values',[
    {'redis_url':'redis://'},
    {'ai_stream_start_id':'invalid'},
    {'ai_heartbeat_path':''},
    {'ai_discovery_limit':25},
])
def test_preflight_rejects_unusable_service_settings(values):
    with pytest.raises(ValueError):
        AppConfig(_env_file=None,ai_mock=True,**values).validate_runtime()


def test_sidecar_password_is_encoded_and_not_in_public_summary():
    config = AppConfig(_env_file=None,ai_api_key='test',tavily_api_key='test',
                       ai_database_url='',ai_database_password='private@secret:/?#%')
    config.validate_runtime()
    assert config.ai_storage_backend == 'postgres'
    assert config.resolved_database_url == (
        'postgresql://tourguide:private%40secret%3A%2F%3F%23%25@knowledge-db:5432/tourguide_knowledge')
    assert 'private' not in json.dumps(config.public_summary())
