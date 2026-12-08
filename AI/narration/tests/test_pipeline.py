"""End-to-end manager checks with injected deterministic service adapters."""
import asyncio
import json
from dataclasses import replace
import pytest
from narration import NarrationManager,Position,Preferences
from narration.config import NarrationConfig
from narration.domain import LocationContext,Lane,Narration
from narration.queueing import QueueManager
from narration.research.domain import ResearchResult,ResearchSource,FactDraft

class Encoder:
    model_name='test';dimensions=384
    def encode_many(self,texts,*,batch_size):
        return [[1.0 if i==sum(map(ord,text))%384 else 0.0 for i in range(384)] for text in texts]

class Client:
    def create(self,messages,**kwargs):
        request=json.loads(messages[-1]['content']);fact=request['fact']
        return dict(content=json.dumps(dict(text='Narration: '+fact['content'],used_fact_ids=[fact['fact_id']])),_finish_reason='stop')

def make_manager(path):
    config=NarrationConfig(research_enabled=False)
    config=replace(config,storage=replace(config.storage,backend='json',json=replace(config.storage.json,path=str(path))),welcome=replace(config.welcome,enabled=False))
    return NarrationManager.build(config,encoder=Encoder(),client_factory=Client,
        resolver=lambda p:LocationContext(p,country='Poland',city='City'))

async def seed(manager):
    await manager.storage.open()
    repo=manager.storage.research_writer()
    area=(await manager.storage.resolve_areas(LocationContext(Position(51,17),country='Poland',city='City')))['city']
    source=repo.upsert_source(url='https://example.org',title='Source',provider='test',evidence_text='Raw evidence')
    place=repo.upsert_place(overture_id='poi',name='Museum',area_id=area,lat=51,lon=17,category='museum',aliases=[])
    for subject in (area,place):
        for i in range(3): repo.add_fact(subject_id=subject,content=f'Historical event {i} concerning {subject}',topic='history',subtopic='',source_ids=[source],worker='test',context=f'Context {i}')
    return area,place

def test_pipeline_waiter_is_woken_without_new_gps_and_ack_controls_history(tmp_path):
    async def run():
        manager=make_manager(tmp_path/'store.json');await seed(manager)
        session=await manager.start_session(Preferences('history',('history',)))
        waiting=asyncio.create_task(manager.next_narration(session.session_id,timeout_s=3))
        await manager.update_position(session.session_id,Position(51,17))
        item=await waiting
        assert item is not None
        before=manager.diagnostics(session.session_id)
        assert not before['used_fact_ids']
        with pytest.raises(RuntimeError): await manager.next_narration(session.session_id,timeout_s=0)
        await manager.acknowledge(session.session_id,item.narration_id)
        assert item.fact_id in manager.diagnostics(session.session_id)['used_fact_ids']
        await manager.wait_for_preparation(session.session_id)
        after=manager.diagnostics(session.session_id)
        json.dumps(after)
        assert all(call['session_id']==session.session_id for call in after['model_calls'])
        assert all('sources' not in json.loads(call['messages'][-1]['content']) for call in after['model_calls'])
        await manager.close()
    asyncio.run(run())

def test_sessions_and_closed_waiters_are_isolated(tmp_path):
    async def run():
        manager=make_manager(tmp_path/'store.json');await seed(manager)
        one=await manager.start_session(Preferences());two=await manager.start_session(Preferences())
        waiting=asyncio.create_task(manager.next_narration(one.session_id))
        await asyncio.sleep(0)
        await manager.close_session(one.session_id)
        assert await waiting is None
        await manager.update_position(two.session_id,Position(51,17))
        item=await manager.next_narration(two.session_id,timeout_s=3)
        assert item
        await manager.acknowledge(two.session_id,item.narration_id,completed=False)
        assert not manager.diagnostics(two.session_id)['used_fact_ids']
        await manager.close()
    asyncio.run(run())

def test_queue_poi_fifo_precedes_area_and_close_unblocks_consumer():
    async def run():
        queue=QueueManager()
        area=Narration('area','a','area',Lane.AREA,'Area')
        poi=Narration('poi','p','old-place',Lane.POI,'POI')
        await queue.enqueue(area);await queue.enqueue(poi)
        assert (await queue.next_narration()).narration_id=='poi'
        assert (await queue.next_narration()).narration_id=='area'
        waiting=asyncio.create_task(queue.next_narration())
        await asyncio.sleep(0);await queue.close()
        assert await waiting is None
    asyncio.run(run())

def test_canonical_json_merges_contexts_and_replays_without_encoding(tmp_path):
    async def run():
        manager=make_manager(tmp_path/'store.json');await manager.storage.open()
        repo=manager.storage.research_writer()
        area=repo.upsert_area(kind='city',name='City',parent_id=None)
        source=repo.upsert_source(url='https://example.org',title='Source',provider='test',evidence_text='Text')
        def write(context): return repo.add_fact(subject_id=area,content='One claim',context=context,topic='history',subtopic='',source_ids=[source],worker='test')
        fid,created=write('First context');assert created
        assert write('Other context')==(fid,False)
        assert write('Other context')==(fid,False)
        assert len(repo.snapshot()['facts'][fid]['contexts'])==2
        await manager.close()
    asyncio.run(run())


def test_research_publishes_excerpts_and_feeds_waiting_session(tmp_path, caplog):
    caplog.set_level('INFO', logger='narration.manager')
    from narration.research import ResearchManager
    from narration.research.wikipedia import WikipediaResearchManager
    from narration.research.workers import WikimediaIngestionWorker
    from narration.research.config import IngestionLimits
    from narration.tests.test_research_regression import FakeWiki,WikiModel
    async def run():
        manager=make_manager(tmp_path/'store.json')
        manager.config=replace(manager.config,research_enabled=True)
        manager.geocoding.resolver=lambda p:LocationContext(p,country='Poland',city='Wrocław',neighbourhood='Nadodrze')
        worker=WikipediaResearchManager(lambda:WikimediaIngestionWorker(FakeWiki(),WikiModel(),manager.storage.research_writer(),IngestionLimits()))
        manager.research=ResearchManager(manager.storage,manager.models,workers=(worker,))
        session=await manager.start_session(Preferences('history'))
        waiting=asyncio.create_task(manager.next_narration(session.session_id,timeout_s=5))
        await manager.update_position(session.session_id,Position(51,17))
        assert await waiting, manager.diagnostics(session.session_id)
        await manager.wait_for_preparation(session.session_id)
        snapshot=await manager.knowledge_snapshot()
        assert any(f.get('kind')=='source_excerpt' for f in snapshot['facts'].values())
        assert any(f.get('kind')=='atomic_fact' for f in snapshot['facts'].values())
        events=manager.diagnostics(session.session_id)['events']
        assert any(e['event']=='sources_ready' for e in events)
        assert not any(e['event']=='research_failed' for e in events)
        starts = [message for message in caplog.messages if message.startswith('Research started ')]
        assert len(starts) == 1
        assert f'session_id={session.session_id}' in starts[0]
        assert "city='Wrocław'" in starts[0]
        await manager.close()
    asyncio.run(run())


def test_material_commit_during_empty_read_is_not_a_lost_wakeup(tmp_path):
    from narration.retrieval.domain import SelectionResult
    async def run():
        manager=make_manager(tmp_path/'store.json');await seed(manager)
        manager.config=replace(manager.config,research_enabled=True)
        original=manager.retrieval
        reading=asyncio.Event();committed=asyncio.Event()
        class Retrieval:
            first=True
            async def select_next(self,request):
                if request.lane==Lane.POI: return SelectionResult(None,'')
                if self.first:
                    self.first=False;reading.set();await committed.wait()
                    return SelectionResult(None,'')  # snapshot was taken before commit
                return await original.select_next(request)
        class Research:
            async def collect(self,request,*,on_source_ready):
                await reading.wait()
                result=ResearchResult('race-test',stored=True)
                await on_source_ready(result)
                committed.set()
                return result
        manager.retrieval=Retrieval();manager.research=Research()
        session=await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id,Position(51,17))
        item=await manager.next_narration(session.session_id,timeout_s=3)
        assert item and item.lane==Lane.AREA
        await manager.close()
    asyncio.run(run())


@pytest.mark.parametrize('research_pending', [False, True])
def test_repeats_facts_after_both_lanes_are_exhausted(tmp_path, monkeypatch, research_pending):
    class PendingResearch:
        async def collect(self, request, *, on_source_ready):
            await asyncio.Event().wait()

    async def run():
        manager = make_manager(tmp_path / 'store.json')
        await seed(manager)
        session = await manager.start_session(Preferences('history'))
        another = await manager.start_session(Preferences('history'))

        try:
            await manager.update_position(another.session_id, Position(51, 17))
            other_item = await manager.next_narration(another.session_id, timeout_s=2)
            assert other_item is not None
            await manager.acknowledge(another.session_id, other_item.narration_id)

            if research_pending:
                monkeypatch.setattr('narration.manager.RESEARCH_REPLAY_GRACE_S', 0.02)
                manager.config = replace(manager.config, research_enabled=True)
                manager.research = PendingResearch()
            await manager.update_position(session.session_id, Position(51, 17))
            used = set()
            lanes = set()
            for index in range(6):
                item = await manager.next_narration(session.session_id, timeout_s=2)
                assert item is not None
                assert item.fact_id not in used
                assert not any(e['event'] == 'narration_cycle_reset'
                               for e in manager.diagnostics(session.session_id)['events'])
                used.add(item.fact_id)
                lanes.add(item.lane)
                await manager.acknowledge(session.session_id, item.narration_id)
                if index < 5:
                    assert set(manager.diagnostics(session.session_id)['used_fact_ids']) == used

            repeated = await manager.next_narration(session.session_id, timeout_s=2)
            assert repeated is not None
            assert repeated.fact_id in used
            assert lanes == {Lane.POI, Lane.AREA}
            diagnostics = manager.diagnostics(session.session_id)
            resets = [e['used_count'] for e in diagnostics['events'] if e['event'] == 'narration_cycle_reset']
            assert resets == [6]
            assert diagnostics['used_fact_ids'] == []
            assert manager.diagnostics(another.session_id)['used_fact_ids'] == [other_item.fact_id]
        finally:
            await manager.close()

    asyncio.run(run())
