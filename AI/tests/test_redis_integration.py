"""Behavior and wire compatibility tests; no external providers required."""
import asyncio
import json
import sqlite3
import uuid
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
import pytest
from narration.domain import Narration, NarrationDelivery, Lane, Position, Preferences, LocationContext
from workers.redis_narration.config import IntegrationConfig
from workers.redis_narration.demo_cache import DemoCache
from workers.redis_narration.input_mapper import InputMapper
from workers.redis_narration.output_mapper import OutputMapper
from workers.redis_narration.manager import RedisNarrationManager
from workers.redis_narration.mock import MockPipeline
from workers.redis_narration.diagnostics import MemoryRedis
from workers.redis_narration.redis_stream_worker import RedisStreamWorker


def event(narration=True, session='external', lat=51):
    return dict(session_id=session, lat=str(lat), lng='17', is_narration=str(narration))


def test_input_and_output_wire_contracts():
    mapped = InputMapper().map(event(False), {'interests':['new_preference','history']},
                              {'language':'en','detail_level':'high'})
    assert mapped.narration is False
    assert mapped.preferences.description == 'new preference, history'
    assert mapped.preferences.language == 'en'
    assert not hasattr(mapped.preferences, 'detail_level')
    with pytest.raises(ValueError): InputMapper().map(event(lat=91))
    with pytest.raises(ValueError): InputMapper().map(event(), {'interests':'history'})
    output = OutputMapper()
    identifier = str(uuid.uuid4())
    area = NarrationDelivery(Narration(identifier,'fact','city',Lane.AREA,'Text'),
        location=LocationContext(Position(51,17),city='City'))
    pois, narration = output.delivery(area)
    assert pois == dict(type='pois',narration_id=identifier,
        data=[dict(name='City',desc='City',photos=[output.config.mock_image_url],lat=51,lng=17)])
    assert narration == dict(type='narration',narration_id=identifier,text='Text')
    async def run():
        place = (await MockPipeline().discover_places(Position(51,17))).places[0]
        message = output.pois((place,))
        row = message['data'][0]
        assert set(row) == {'name','desc','photos','lat','lng'}
        assert row['desc'] == row['name']
        assert len(row['photos']) == 1
        assert row['lng'] == 17
        uuid.UUID(message['narration_id'])
    asyncio.run(run())


def test_sequential_delivery_needs_no_playback_ack_and_refreshes_preferences():
    async def run():
        redis, pipeline = MemoryRedis(), MockPipeline()
        manager = RedisNarrationManager(pipeline,redis)
        redis.values['preferences:external'] = json.dumps({'interests':['nature']})
        redis.values['narration:external'] = json.dumps({'language':'en'})
        await manager.submit('1',event())
        await manager.wait_idle()
        redis.values['preferences:external'] = json.dumps({'interests':['anything_new']})
        await manager.submit('2',event())
        await manager.wait_idle()
        assert [r['message']['type'] for r in redis.published] == ['pois','narration','pois','narration']
        assert redis.published[0]['message']['narration_id'] == redis.published[1]['message']['narration_id']
        assert redis.published[0]['message']['narration_id'] != redis.published[2]['message']['narration_id']
        assert len(pipeline.sessions) == 1
        assert next(iter(pipeline.sessions.values()))['preferences'].tags == ('anything_new',)
        await manager.close()
    asyncio.run(run())


def test_inflight_duplicate_requests_are_coalesced_and_sessions_isolated():
    async def run():
        redis, pipeline = MemoryRedis(), MockPipeline()
        manager = RedisNarrationManager(pipeline,redis)
        await manager.submit('1',event())
        await manager.submit('2',event())
        await manager.submit('3',event(session='other'))
        await manager.wait_idle()
        assert len(redis.published) == 4
        assert len(pipeline.sessions) == 2
        assert any(e['event']=='coalesced' for e in manager.events)
        await manager.close()
    asyncio.run(run())


def test_latest_planning_location_wins_even_before_job_starts():
    async def run():
        redis = MemoryRedis()
        manager = RedisNarrationManager(MockPipeline(),redis)
        await manager.submit('1',event(False,lat=50))
        await manager.submit('2',event(False,lat=52))
        await manager.submit('3',event(False,lat=53))
        await manager.wait_idle()
        assert len(redis.published) == 1
        assert redis.published[0]['message']['data'][0]['lat'] == 53
        assert any(e['event']=='stale_plan_discarded' for e in manager.events)
        await manager.close()
    asyncio.run(run())


def test_publication_failure_releases_fragment_for_retry():
    async def run():
        redis, pipeline = MemoryRedis(), MockPipeline()
        manager = RedisNarrationManager(pipeline,redis)
        redis.fail_type = 'narration'
        await manager.handle('1',event())
        state = next(iter(pipeline.sessions.values()))
        identifier = state['delivery'].narration.narration_id
        redis.fail_type = None
        await manager.handle('2',event())
        assert state['delivery'] is None
        assert redis.published[-1]['message']['narration_id'] == identifier
        await manager.close()
    asyncio.run(run())


def test_demo_cache_replays_a_loop_without_regenerating_narration(tmp_path):
    class CountingPipeline(MockPipeline):
        requests = []

        async def reserve_next_narration(self, session_id, **kwargs):
            self.requests.append(self.sessions[session_id]['position'].lat)
            return await super().reserve_next_narration(session_id, **kwargs)

    async def run():
        path = tmp_path / 'demo.sqlite3'
        redis, pipeline = MemoryRedis(), CountingPipeline()

        def build():
            return RedisNarrationManager(
                pipeline, redis, demo_cache=DemoCache(path, radius_m=200, exit_m=150, return_m=50),
            )

        async def send(lat, session='external', narration=True):
            before = len(redis.published)
            await manager.submit(str(before), event(narration, session=session, lat=lat))
            await manager.wait_idle()
            return [row['message'] for row in redis.published[before:]]

        start, far, overlap = 51.0, 51.003, 51.0017
        manager = build()
        try:
            await send(far, narration=False)
            original = await send(start)
            assert [message['type'] for message in original] == ['pois', 'narration']
            assert await send(start) == []
            await send(far)
            await manager.close()

            manager = build()
            assert await send(overlap) == []  # Both close enough to match, still outside the start gate.
            replayed = await send(start + 0.0003)
            assert replayed[1]['text'] == original[1]['text']
            assert replayed[0]['data'] == original[0]['data']
            assert replayed[0]['narration_id'] == replayed[1]['narration_id']
            assert replayed[1]['narration_id'] != original[1]['narration_id']
            assert (await send(far))[0]['data'][0]['lat'] == far

            redis.values['preferences:new'] = '{"interests":"invalid but irrelevant to cache hits"}'
            redis.fail_type = 'narration'
            assert (await send(overlap, session='new'))[-1]['type'] == 'error'
            redis.fail_type = None
            assert (await send(overlap, session='new'))[0]['data'][0]['lat'] == far
            assert (await send(overlap, session='new'))[0]['data'][0]['lat'] == start
            assert await send(overlap, session='new') == []
            assert pipeline.requests == [start, far]
        finally:
            await manager.close()

    asyncio.run(run())


def test_record_demo_always_generates_and_records_multiple_fragments_at_one_position(tmp_path):
    class RecordingPipeline(MockPipeline):
        requests = 0

        async def reserve_next_narration(self, session_id, **kwargs):
            self.requests += 1
            delivery = await super().reserve_next_narration(session_id, **kwargs)
            narration = replace(
                delivery.narration, text=f'Fragment {self.requests}', is_welcome=self.requests == 1,
            )
            return replace(delivery, narration=narration)

    async def run():
        path = tmp_path / 'recording.sqlite3'
        redis, pipeline = MemoryRedis(), RecordingPipeline()
        cache = DemoCache(path, radius_m=200, exit_m=150, return_m=50)
        recorder = RedisNarrationManager(pipeline, redis, demo_cache=cache, record_demo=True)
        try:
            for entry_id in ('1', '2', '3'):
                await recorder.handle(entry_id, event())
            assert pipeline.requests == 3
            with closing(sqlite3.connect(path)) as db:
                assert db.execute('SELECT count(*) FROM clips').fetchone()[0] == 2
                assert db.execute('SELECT count(*) FROM tour_progress').fetchone()[0] == 0
                assert db.execute('SELECT count(*) FROM published_clips').fetchone()[0] == 0
        finally:
            await recorder.close()

        redis.published.clear()
        replay = RedisNarrationManager(pipeline, redis, demo_cache=cache)
        try:
            for entry_id in ('4', '5', '6'):
                await replay.handle(entry_id, event(session='show'))
            texts = [row['message']['text'] for row in redis.published if row['message']['type'] == 'narration']
            assert texts == ['Fragment 2', 'Fragment 3']
            assert pipeline.requests == 3
        finally:
            await replay.close()

    asyncio.run(run())


def test_demo_cache_upgrade_preserves_existing_replay_progress(tmp_path):
    path = tmp_path / 'legacy.sqlite3'
    identifier = str(uuid.uuid4())
    messages = (
        {'type': 'pois', 'narration_id': identifier, 'data': []},
        {'type': 'narration', 'narration_id': identifier, 'text': 'Original text'},
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE clips (id INTEGER PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL,
                messages TEXT NOT NULL, UNIQUE (lat, lon));
            CREATE TABLE published_clips (session_id TEXT NOT NULL, clip_id INTEGER NOT NULL,
                PRIMARY KEY (session_id, clip_id));
            INSERT INTO published_clips VALUES ('original', 42);
        """)
        db.execute('INSERT INTO clips VALUES (42, 51, 17, ?)', (json.dumps(messages),))

    cache = DemoCache(path, radius_m=200, exit_m=150, return_m=50)
    position = Position(51, 17)
    assert cache.lookup('original', position) == (True, None)
    covered, clip = cache.lookup('new', position)
    assert covered and clip.id == 42
    assert clip.messages[1]['text'] == 'Original text'
    cache.save_published(position, messages)
    cache.save_published(position, (messages[0], {**messages[1], 'text': 'Different text'}))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('SELECT count(*) FROM clips').fetchone()[0] == 2


def test_empty_discovery_and_area_delivery_are_valid():
    class Pipeline(MockPipeline):
        async def discover_places(self,*args):
            return SimpleNamespace(places=(),observations=(),cache_hit=False)
        async def reserve_next_narration(self, session_id, **kwargs):
            return NarrationDelivery(Narration(str(uuid.uuid4()),'f','city',Lane.AREA,'Area narration'),
                location=LocationContext(self.sessions[session_id]['position'],city='City'))
    async def run():
        redis = MemoryRedis()
        manager = RedisNarrationManager(Pipeline(),redis)
        await manager.handle('1',event(False))
        await manager.handle('2',event())
        assert [r['message']['type'] for r in redis.published] == ['pois','pois','narration']
        assert redis.published[0]['message']['data']==[]  # Empty planner result remains valid.
        assert redis.published[1]['message']['data'][0]['name']=='City'
        assert redis.published[1]['message']['data'][0]['lat']==51
        await manager.close()
    asyncio.run(run())


def test_cleanup_retains_reconnect_window_then_closes_missing_session():
    async def run():
        redis = MemoryRedis()
        manager = RedisNarrationManager(MockPipeline(),redis)
        await manager.handle('1',event())
        await manager.cleanup()
        state = manager.registry.sessions['external']
        assert state.missing_since is not None
        await manager.cleanup()
        assert 'external' in manager.registry.sessions
        state.missing_since -= 61
        await manager.cleanup()
        assert not manager.registry.sessions
        await manager.close()
    asyncio.run(run())


def test_deadline_covers_semaphore_wait_and_errors_do_not_stop_next_request():
    class Slow(MockPipeline):
        async def discover_places(self,*args):
            await asyncio.sleep(1)
    async def run():
        redis = MemoryRedis()
        config = replace(IntegrationConfig(), narration_wait_s=.01,request_timeout_s=.03,max_concurrent_requests=1)
        manager = RedisNarrationManager(Slow(),redis,config=config)
        await manager.submit('1',event(False))
        await manager.submit('2',event(False,session='other'))
        await asyncio.wait_for(manager.wait_idle(),.5)
        assert len(redis.published)==2
        assert all(row['message']['type']=='error' for row in redis.published)
        await manager.close()
    asyncio.run(run())


def test_reader_resolves_dollar_once_and_closes_resources():
    class Client(MemoryRedis):
        def __init__(self): super().__init__();self.reads=[]
        async def xrevrange(self,*args,**kwargs): return [('100-0',{})]
        async def xread(self,streams,**kwargs):
            self.reads.append(streams.copy())
            if len(self.reads)==1:return [('location:events',[('101-0',event(False))])]
            if len(self.reads)==2:return []
            raise asyncio.CancelledError()
    async def run():
        client=Client();manager=RedisNarrationManager(MockPipeline(),client)
        worker=RedisStreamWorker(manager)
        with pytest.raises(asyncio.CancelledError): await worker.run_async()
        assert list(client.reads[0].values())==['100-0']
        assert list(client.reads[-1].values())==['101-0']
        assert client.closed
    asyncio.run(run())


def test_absent_pubsub_subscriber_does_not_consume_narration():
    class Disconnected(MemoryRedis):
        async def publish(self,*args): return 0
    async def run():
        client=Disconnected();pipeline=MockPipeline()
        manager=RedisNarrationManager(pipeline,client)
        await manager.handle('1',event())
        assert next(iter(pipeline.sessions.values()))['delivery'] is not None
        await manager.close()
    asyncio.run(run())


def test_process_model_call_limit_applies_to_real_threaded_clients():
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from narration.models.manager import ModelManager
    from narration.models.config import ModelsConfig
    from narration.diagnostics.demo import DemoEncoder
    lock=threading.Lock()
    counts={'active':0,'peak':0}
    class Client:
        def create(self,*args,**kwargs):
            with lock:
                counts['active']+=1
                counts['peak']=max(counts['peak'],counts['active'])
            try:
                time.sleep(.02)
                return {'content':'ok'}
            finally:
                with lock: counts['active']-=1
    models=ModelManager(ModelsConfig(max_concurrent_calls=2),encoder=DemoEncoder(),client_factory=Client)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results=list(executor.map(lambda _:models.sync_client().create([]),range(8)))
    assert len(results)==8
    assert counts['peak']==2
