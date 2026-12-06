"""Composition root for the production async worker and explicit offline mock."""
from dataclasses import replace
from pathlib import Path
import redis.asyncio as redis
from config import AppConfig
from workers.redis_narration.config import RedisWorkerConfig, IntegrationConfig
from workers.redis_narration.demo_cache import DemoCache
from workers.redis_narration.manager import RedisNarrationManager
from workers.redis_narration.redis_stream_worker import RedisStreamWorker

def build_redis_narration_worker(app_config=None, *, pipeline=None, client=None):
    settings = app_config or AppConfig()
    if pipeline is None:
        if not settings.uses_live_pipeline:
            from workers.redis_narration.mock import MockPipeline
            pipeline = MockPipeline()
        else:
            from narration.config import NarrationConfig
            from narration.manager import NarrationManager
            config = NarrationConfig(research_enabled=settings.ai_research_enabled)
            config = replace(config,
                models=replace(config.models,base_url=settings.ai_base_url,
                    research_model=settings.ai_research_model, narration_model=settings.ai_narration_model,
                    max_concurrent_calls=settings.ai_max_model_calls, encoder_model=settings.ai_encoder_model),
                storage=replace(config.storage,backend=settings.ai_storage_backend,json=replace(config.storage.json,path=settings.ai_knowledge_path)),
                discovery=replace(config.discovery,radius_m=settings.ai_discovery_radius_m,
                    limit=settings.ai_discovery_limit,timeout_s=settings.ai_discovery_timeout_s),
                generation=replace(config.generation,timeout_s=settings.ai_model_timeout_s),
                retrieval=replace(config.retrieval,poi_radius_m=settings.ai_poi_radius_m),
                research=replace(config.research,limits=replace(config.research.limits,
                    model_timeout_s=settings.ai_model_timeout_s)))
            pipeline = NarrationManager.build(config,api_key=settings.ai_api_key,
                web_api_key=settings.tavily_api_key,database_url=settings.resolved_database_url,user_agent=settings.ai_user_agent)
    stream = RedisWorkerConfig(redis_url=settings.redis_url, stream_key=settings.ai_stream_key,
        pubsub_prefix=settings.ai_pubsub_prefix, pref_cache=settings.redis_pref_cache,
        block_ms=settings.ai_stream_block_ms, count=settings.ai_stream_count,
        start_id=settings.ai_stream_start_id, heartbeat_path=settings.ai_heartbeat_path)
    client = client if client is not None else redis.from_url(stream.redis_url,decode_responses=True,
        socket_timeout=stream.block_ms/1000+5, socket_connect_timeout=5)
    integration = IntegrationConfig(mock_image_url=settings.ai_mock_image_url,
        narration_wait_s=settings.ai_narration_wait_s, request_timeout_s=settings.ai_request_timeout_s,
        max_concurrent_requests=settings.ai_max_concurrent_requests, session_idle_s=settings.ai_session_idle_s,
        max_pending_requests=settings.ai_max_pending_requests, publish_timeout_s=settings.ai_publish_timeout_s,
        reconnect_grace_s=settings.ai_reconnect_grace_s, cleanup_interval_s=settings.ai_cleanup_interval_s,
        shutdown_timeout_s=settings.ai_shutdown_timeout_s,
        warm_encoder_on_start=settings.ai_warm_encoder_on_start)
    demo_cache = None
    if settings.demo_replay or settings.record_demo:
        demo_cache = DemoCache(
            Path(__file__).with_name('data') / 'demo_replay.sqlite3',
            radius_m=settings.demo_cache_radius_m,
            exit_m=settings.demo_start_exit_m,
            return_m=settings.demo_start_return_m,
        )
    manager = RedisNarrationManager(
        pipeline, client, config=integration, stream_config=stream, demo_cache=demo_cache,
        record_demo=settings.record_demo,
    )
    return RedisStreamWorker(manager,client=client,config=stream)
