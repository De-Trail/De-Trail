import asyncio
from dataclasses import replace
from narration.domain import Position, Preferences, Lane
from narration.tests.test_pipeline import make_manager, seed


def test_delivery_release_reuses_id_and_confirmation_advances_without_playback(tmp_path):
    async def run():
        manager = make_manager(tmp_path/'knowledge.json')
        await seed(manager)
        session = await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id,Position(51,17))
        await manager.wait_for_preparation(session.session_id)
        first = await manager.reserve_next_narration(session.session_id,timeout_s=2)
        assert first.place and first.place.name=='Museum'
        await manager.release_delivery(session.session_id,first.narration.narration_id)
        again = await manager.reserve_next_narration(session.session_id,timeout_s=0)
        assert again == first
        await manager.confirm_delivery(session.session_id,again.narration.narration_id)
        second = await manager.reserve_next_narration(session.session_id,timeout_s=2)
        assert second and second.narration.fact_id!=first.narration.fact_id
        assert first.narration.fact_id in manager.diagnostics(session.session_id)['used_fact_ids']
        await manager.confirm_delivery(session.session_id,second.narration.narration_id)
        await manager.close()
    asyncio.run(run())


def test_preference_update_invalidates_ready_fragments_but_keeps_history(tmp_path):
    async def run():
        manager = make_manager(tmp_path/'knowledge.json');await seed(manager)
        session = await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id,Position(51,17))
        await manager.wait_for_preparation(session.session_id)
        old_ids={r.narration.narration_id for r in manager._state(session.session_id).queue.state().ready}
        await manager.update_preferences(session.session_id,Preferences('new topic',language='en'))
        await manager.wait_for_preparation(session.session_id)
        new_ids={r.narration.narration_id for r in manager._state(session.session_id).queue.state().ready}
        assert old_ids.isdisjoint(new_ids)
        assert manager._state(session.session_id).session.preferences.language=='en'
        await manager.close()
    asyncio.run(run())


def test_semantic_similarity_is_the_only_preference_score():
    from narration.retrieval.manager import RetrievalManager
    from narration.retrieval.domain import RetrievalRequest
    from narration.domain import Fact, LocationContext
    from narration.models.domain import Embedding
    class Models:
        model_name='test'
        async def encode(self,texts): return (Embedding('test',(1.,0.)),)
    class Storage:
        async def resolve_areas(self,location): return {'city':'city'}
        async def find_facts(self,query):
            return (Fact('a','city','Unrelated','history',tags=('history',),embedding=(0.,1.),embedding_model='test'),
                    Fact('b','city','Relevant','other',embedding=(1.,0.),embedding_model='test'))
    async def run():
        manager=RetrievalManager(Storage(),Models())
        result=await manager.select_next(RetrievalRequest(LocationContext(Position(51,17),city='City'),
            Preferences('history',('history',)),Lane.AREA))
        assert result.selected.fact_id=='b'
        assert all(row.score==row.similarity and row.tag_match is False for row in result.ranked)
    asyncio.run(run())


def test_cancelled_metadata_read_releases_the_same_delivery(tmp_path):
    async def run():
        manager=make_manager(tmp_path/'knowledge.json');await seed(manager)
        session=await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id,Position(51,17))
        await manager.wait_for_preparation(session.session_id)
        original=manager.storage.get_place
        reading=asyncio.Event()
        async def delayed(identifier):
            reading.set()
            await asyncio.Event().wait()
        manager.storage.get_place=delayed
        task=asyncio.create_task(manager.reserve_next_narration(session.session_id))
        await reading.wait()
        identifier=manager._state(session.session_id).delivery.narration.narration_id
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
        state=manager._state(session.session_id)
        assert state.playing is None and not state.requesting
        assert state.retry_delivery.narration.narration_id==identifier
        manager.storage.get_place=original
        delivery=await manager.reserve_next_narration(session.session_id,timeout_s=0)
        assert delivery.narration.narration_id==identifier
        await manager.confirm_delivery(session.session_id,identifier)
        await manager.close()
    asyncio.run(run())


def test_research_cancellation_waits_before_closing_http_session():
    import threading
    from types import SimpleNamespace
    from narration.research.execution import run_worker
    from narration.research.domain import ResearchRequest
    from narration.domain import LocationContext
    async def run():
        started=threading.Event();finish=threading.Event();closed=threading.Event()
        class Worker:
            client=SimpleNamespace(session=SimpleNamespace(close=closed.set))
            def run(self,location):
                started.set();finish.wait(2)
                assert not closed.is_set()
                return SimpleNamespace()
        task=asyncio.create_task(run_worker(Worker,ResearchRequest(LocationContext(Position(51,17)))))
        while not started.is_set(): await asyncio.sleep(.001)
        task.cancel()
        await asyncio.sleep(.01)
        assert not closed.is_set()
        finish.set()
        try: await task
        except asyncio.CancelledError: pass
        assert closed.is_set()
    asyncio.run(run())
