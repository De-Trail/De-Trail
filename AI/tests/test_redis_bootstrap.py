from config import AppConfig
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


def test_demo_flag_opens_cache_only_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr('bootstrap.__file__', str(tmp_path / 'bootstrap.py'))
    path = tmp_path / 'data' / 'demo_replay.sqlite3'

    worker = build_redis_narration_worker(AppConfig(ai_mock=True, demo_replay=False))
    assert worker.manager.demo_cache is None
    assert not path.exists()

    worker = build_redis_narration_worker(AppConfig(
        ai_mock=True, demo_replay=True, demo_cache_radius_m=250,
        demo_start_exit_m=160, demo_start_return_m=55,
    ))
    cache = worker.manager.demo_cache
    assert path.is_file()
    assert (cache.radius_m, cache.exit_m, cache.return_m) == (250, 160, 55)


def test_record_demo_wires_live_pipeline_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr('bootstrap.__file__', str(tmp_path / 'bootstrap.py'))
    worker = build_redis_narration_worker(AppConfig(
        ai_mock=True, demo_replay=False, record_demo=True,
    ))
    assert isinstance(worker.manager.pipeline, NarrationManager)
    assert worker.manager.record_demo
    assert (tmp_path / 'data' / 'demo_replay.sqlite3').is_file()
