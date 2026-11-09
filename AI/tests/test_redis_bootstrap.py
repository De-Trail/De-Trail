from app_config import AppConfig
from bootstrap import build_redis_narration_worker
from workers.redis_narration.redis_stream_worker import RedisStreamWorker
from workers.redis_narration.mock import MockPipeline
from narration.manager import NarrationManager

def test_mock_redis_transport_is_explicit():
    worker = build_redis_narration_worker(AppConfig(ai_mock=True))
    assert isinstance(worker, RedisStreamWorker)
    assert isinstance(worker.manager.pipeline, MockPipeline)

def test_live_transport_wires_pipeline_without_opening_providers():
    worker = build_redis_narration_worker(AppConfig(ai_mock=False))
    assert isinstance(worker.manager.pipeline, NarrationManager)
    assert not worker.manager.pipeline._opened
    assert worker.manager.pipeline.config.generation.timeout_s == 600
