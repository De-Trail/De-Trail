"""Application API: session isolation, background preparation and FIFO delivery."""
from __future__ import annotations
import asyncio
import logging
import time
import uuid
from collections import deque, OrderedDict
from dataclasses import asdict, replace
from narration.domain import Session, Lane, Position, Preferences, Narration, NarrationDelivery
from narration.config import NarrationConfig
from narration.runtime import SessionRuntime
from narration.queueing.manager import QueueManager
from narration.retrieval.domain import RetrievalRequest
from narration.generation.domain import GenerationRequest
from narration.research.domain import ResearchRequest
from narration.helpers import research_context_key, moved_beyond_research_coverage, diagnostic_value
from narration.domain import LocationContext
from narration.geocoding.steps import GeocodingStep
from narration.discovery.steps import DiscoveryStep
from narration.research.steps import ResearchStep
from narration.storage.steps import StorageStep
from narration.retrieval.steps import RetrievalStep
from narration.generation.steps import GenerationStep
from narration.models.steps import ModelsStep
from narration.welcome.steps import WelcomeStep
from narration.welcome.manager import WelcomeManager
from narration.welcome.domain import WelcomeRequest

logger = logging.getLogger(__name__)
RESEARCH_REPLAY_GRACE_S = 5.0


class NarrationManager:

    @classmethod
    def build(cls, config=None, *, api_key='', web_api_key='', database_url='', resolver=None, encoder=None, client_factory=None, user_agent='De-Trail/1.0'):
        """Wire process-owned concrete stages without opening network connections."""
        from narration.models.manager import ModelManager
        from narration.storage.manager import StorageManager
        from narration.geocoding.manager import GeocodingManager
        from narration.retrieval.manager import RetrievalManager
        from narration.generation.manager import GenerationManager
        from narration.research.manager import ResearchManager
        from narration.discovery.manager import DiscoveryManager
        config = config or NarrationConfig()
        models = ModelManager(config.models, api_key=api_key, encoder=encoder, client_factory=client_factory)
        storage = StorageManager(models, config.storage, database_url=database_url)
        return cls(geocoding=GeocodingManager(config.geocoding, resolver=resolver, user_agent=user_agent), retrieval=RetrievalManager(storage, models, config.retrieval), generation=GenerationManager(models, config.generation), storage=storage, discovery=DiscoveryManager(storage, config.discovery), research=ResearchManager(storage, models, config.research, web_api_key=web_api_key, user_agent=user_agent) if config.research_enabled else None, models=models, config=config)

    def __init__(self, *, geocoding: GeocodingStep, retrieval: RetrievalStep,
                 generation: GenerationStep, storage: StorageStep,
                 research: ResearchStep | None = None, models: ModelsStep | None = None,
                 discovery: DiscoveryStep | None = None, welcome: WelcomeStep | None = None,
                 config: NarrationConfig | None = None):
        self.geocoding = geocoding
        self.retrieval = retrieval
        self.generation = generation
        self.storage = storage
        self.research = research
        self.discovery = discovery
        self.models = models
        self.config = config or NarrationConfig()
        self.welcome = welcome or WelcomeManager(self.config.welcome)
        self._sessions = {}
        self._closed_sessions = OrderedDict()
        self._closed = False
        self._open_lock = asyncio.Lock()
        self._opened = False

    def _state(self, session_id):
        if session_id not in self._sessions:
            raise KeyError('Unknown session')
        return self._sessions[session_id]

    def _event(self, state, event, **data):
        state.events.append(dict(time=time.time(), event=event, **data))

    async def start_session(self, preferences: Preferences) -> Session:
        async with self._open_lock:
            if self._closed:
                raise RuntimeError('Narration manager closed')
            if not self._opened:
                await self.storage.open()
                self._opened = True
        session = Session(uuid.uuid4().hex, preferences)
        state = SessionRuntime(session, QueueManager(self.config.queueing), history=deque(maxlen=self.config.history_size), events=deque(maxlen=self.config.diagnostic_events))
        self._sessions[session.session_id] = state
        self._event(state, 'session_started')
        return session

    async def wait_for_preparation(self, session_id):
        """Diagnostic barrier; production consumers use next_narration directly."""
        state = self._state(session_id)
        while state.tasks or state.research_task:
            await asyncio.gather(*list(state.tasks.values()), *([state.research_task] if state.research_task else []), return_exceptions=True)

    async def update_position(self, session_id: str, position: Position) -> None:
        state = self._state(session_id)
        async with state.lock:
            if state.closed:
                raise RuntimeError('Session closed')
            state.revision += 1
            revision = state.revision
        try:
            result = await self.geocoding.resolve(position)
            location = result.location
        except Exception as exc:
            # A first greeting can still be delivered when reverse geocoding fails.
            if not self.config.welcome.enabled or state.welcome_sent:
                raise
            location = LocationContext(position)
            self._event(state, 'geocoding_failed', error=f'{type(exc).__name__}: {exc}')
        async with state.lock:
            if state.closed or revision != state.revision:
                return
            state.location = location
            self._event(state, 'position', location=asdict(location), revision=revision)
            if self.config.welcome.enabled and not state.welcome_sent and state.welcome is None:
                greeting = await self.welcome.prepare(WelcomeRequest(location, state.session.preferences.language))
                state.welcome = Narration(uuid.uuid4().hex, '', '', Lane.AREA, greeting.text, is_welcome=True)
                state.welcome_ready.set()
                self._event(state, 'welcome_ready', welcome=asdict(greeting))
            key = research_context_key(location)
            refresh = moved_beyond_research_coverage(position, state.research_origin, self.config.research.poi.radius_m)
            if self.research and self.config.research_enabled and (key != state.research_key or refresh):
                state.research_key = key
                state.research_origin = position
                state.research_pending = location
                if state.research_task is None:
                    state.research_task = asyncio.create_task(self._research(state))
        await self._refill(state)

    async def _research(self, state):
        try:
            while state.research_pending is not None and (not state.closed):
                location = state.research_pending
                state.research_pending = None

                async def source_ready(result):
                    if not getattr(result, 'stored', False):
                        await self.storage.save_research(result)
                    state.material_revision += 1
                    self._event(state, 'sources_ready', worker=result.worker)
                    await self._refill(state)
                logger.info(
                    'Research started session_id=%s city=%r district=%r neighbourhood=%r',
                    state.session.session_id, location.city, location.district, location.neighbourhood,
                )
                result = await self.research.collect(ResearchRequest(location), on_source_ready=source_ready)
                await self.storage.save_research(result)
                state.material_revision += 1
                self._event(state, 'research_finished', reports=result.reports, errors=result.errors)
                await self._refill(state)
        except Exception as exc:
            self._event(state, 'research_failed', error=f'{type(exc).__name__}: {exc}')
        finally:
            state.research_task = None
            if state.repeat_timer is not None:
                await self._refill(state)

    async def _refill(self, state):
        async with state.lock:
            if state.closed or state.location is None:
                return

            lanes = (Lane.AREA, Lane.POI)
            ready = state.queue.state().ready
            excluded = frozenset(state.used | state.reserved | state.failed)
            snapshot = (state.revision, state.material_revision, excluded)
            exhausted = {lane for lane in lanes if state.exhausted.get(lane) == snapshot}
            can_repeat = (
                bool(state.used) and len(exhausted) == len(lanes)
                and not (state.tasks or ready or state.reserved or state.playing
                         or state.delivery or state.retry_delivery)
            )
            if can_repeat and state.research_task is not None:
                loop = asyncio.get_running_loop()
                if state.repeat_timer is None:
                    def resume_after_research_grace():
                        timer.cancel()  # Mark the grace period elapsed before rechecking the session.
                        loop.create_task(self._refill(state))

                    timer = loop.call_later(RESEARCH_REPLAY_GRACE_S, resume_after_research_grace)
                    state.repeat_timer = timer
                    return
                if not state.repeat_timer.cancelled():
                    return

            if state.repeat_timer is not None:
                state.repeat_timer.cancel()
                state.repeat_timer = None
            if can_repeat:
                used_count = len(state.used)
                state.used.clear()
                state.exhausted.clear()
                exhausted.clear()
                excluded = frozenset(state.reserved | state.failed)
                self._event(state, 'narration_cycle_reset', used_count=used_count)
                logger.info('Narration cycle reset session_id=%s used=%d', state.session.session_id, used_count)

            for lane in lanes:
                if lane in exhausted or lane in state.tasks or any(i.narration.lane == lane for i in ready):
                    continue
                state.tasks[lane] = asyncio.create_task(
                    self._prepare(state, lane, state.location, state.revision, state.material_revision, excluded),
                )

    async def _prepare(self, state, lane, location, revision, material_revision, excluded):
        fact = None
        started = time.perf_counter()
        generation_started = None
        phase = 'selection'
        settings_revision = state.settings_revision
        empty_selection = False
        try:
            result = await self.retrieval.select_next(RetrievalRequest(location, state.session.preferences, lane, excluded))
            self._event(state, 'material_selected', lane=lane.value, selection=asdict(result))
            fact = result.selected
            if fact is None:
                empty_selection = True
                logger.info('No narration material session_id=%s lane=%s excluded=%d used=%d failed=%d selection_seconds=%.3f',
                    state.session.session_id,lane.value,len(excluded),len(state.used),len(state.failed),time.perf_counter()-started)
                return
            logger.info('Narration material selected session_id=%s lane=%s fact_id=%s subject_id=%s kind=%s selection_seconds=%.3f',
                state.session.session_id,lane.value,fact.fact_id,fact.subject_id,fact.kind.value,time.perf_counter()-started)
            async with state.lock:
                if state.closed or revision != state.revision:
                    logger.info('Narration preparation skipped session_id=%s lane=%s fact_id=%s reason=closed_or_position_changed',
                                state.session.session_id,lane.value,fact.fact_id)
                    return
                if fact.fact_id in state.used | state.reserved | state.failed:
                    logger.info('Narration preparation skipped session_id=%s lane=%s fact_id=%s reason=used_reserved_or_failed',
                                state.session.session_id,lane.value,fact.fact_id)
                    return
                state.reserved.add(fact.fact_id)
                request = GenerationRequest(fact, result.subject_name, lane, state.session.preferences, state.history[-1] if state.history else None, state.playing or state.welcome, frozenset(state.used), state.session.session_id)
            phase = 'generation'
            generation_started = time.perf_counter()
            logger.info('Narration generation started session_id=%s lane=%s fact_id=%s subject_id=%s',
                        state.session.session_id,lane.value,fact.fact_id,fact.subject_id)
            self._event(state, 'generation_started', request=asdict(request))
            narration = await self.generation.generate(request)
            if (narration.fact_id, narration.subject_id, narration.lane) != (fact.fact_id, fact.subject_id, lane) or not narration.text.strip():
                raise ValueError('Generator returned incompatible narration')
            async with state.lock:
                if state.closed or settings_revision != state.settings_revision:
                    state.reserved.discard(fact.fact_id)
                    logger.info('Narration result discarded session_id=%s lane=%s fact_id=%s reason=closed_or_settings_changed generation_seconds=%.3f',
                        state.session.session_id,lane.value,fact.fact_id,time.perf_counter()-generation_started)
                    return
                await state.queue.enqueue(narration)
                self._event(state, 'generation_ready', narration=asdict(narration))
                logger.info('Narration generation ready session_id=%s lane=%s fact_id=%s narration_id=%s generation_seconds=%.3f total_seconds=%.3f',
                    state.session.session_id,lane.value,fact.fact_id,narration.narration_id,
                    time.perf_counter()-generation_started,time.perf_counter()-started)
        except asyncio.CancelledError:
            logger.info('Narration preparation cancelled session_id=%s lane=%s fact_id=%s phase=%s seconds=%.3f',
                state.session.session_id,lane.value,fact.fact_id if fact else None,phase,time.perf_counter()-started)
            raise
        except Exception as exc:
            logger.exception('Narration preparation failed session_id=%s lane=%s fact_id=%s subject_id=%s phase=%s seconds=%.3f',
                state.session.session_id,lane.value,fact.fact_id if fact else None,
                fact.subject_id if fact else None,phase,time.perf_counter()-started)
            if fact:
                state.reserved.discard(fact.fact_id)
                state.failed.add(fact.fact_id)
            self._event(state, 'generation_failed', lane=lane.value, error=f'{type(exc).__name__}: {exc}')
        finally:
            async with state.lock:
                state.tasks.pop(lane, None)
                if empty_selection:
                    state.exhausted[lane] = (revision, material_revision, excluded)
                refresh = empty_selection or revision != state.revision or material_revision != state.material_revision
            if refresh:
                await self._refill(state)

    async def update_preferences(self, session_id: str, preferences: Preferences) -> None:
        state = self._state(session_id)
        async with state.lock:
            if preferences == state.session.preferences:
                return
            if state.delivery or state.playing or state.requesting:
                raise RuntimeError('Cannot change preferences during a delivery reservation')
            state.session = replace(state.session, preferences=preferences)
            state.settings_revision += 1
            state.revision += 1
            old_queue = state.queue
            for row in old_queue.state().ready:
                state.reserved.discard(row.narration.fact_id)
            if state.retry_delivery:
                state.reserved.discard(state.retry_delivery.narration.fact_id)
                state.retry_delivery = None
            state.failed.clear()
            if not state.welcome_sent:
                state.welcome = None
                state.welcome_ready.clear()
            state.queue = QueueManager(self.config.queueing)
            self._event(state, 'preferences_updated', preferences=asdict(preferences))
        await old_queue.close()
        await self._refill(state)

    async def discover_places(self, position: Position, preferences: Preferences | None = None):
        if self.discovery is None:
            raise RuntimeError('Discovery stage is not configured')
        await self.storage.open()
        location = (await self.geocoding.resolve(position)).location
        from narration.discovery.domain import DiscoveryRequest
        return await self.discovery.discover(DiscoveryRequest(location, preferences or Preferences()))

    async def _take_next(self, state, timeout_s):
        # A receiver may start before the first GPS result is available.
        if self.config.welcome.enabled and not state.welcome_sent:
            if not state.welcome_ready.is_set():
                if timeout_s == 0:
                    return None
                try:
                    if timeout_s is None:
                        await state.welcome_ready.wait()
                    else:
                        await asyncio.wait_for(state.welcome_ready.wait(), timeout_s)
                except asyncio.TimeoutError:
                    return None
            if state.closed:
                return None
            if state.welcome is not None:
                return state.welcome
        return await state.queue.next_narration(timeout_s=timeout_s)

    async def reserve_next_narration(self, session_id: str, *, timeout_s=None):
        """Reserve delivery atomically, including cancellation during metadata reads."""
        state = self._state(session_id)
        item = None
        async with state.lock:
            if state.closed:
                return None
            if state.delivery or state.playing or state.requesting:
                raise RuntimeError('A delivery is already in progress')
            state.requesting = True
            if state.retry_delivery:
                item = state.retry_delivery.narration
                state.delivery = state.retry_delivery
                state.retry_delivery = None
                state.playing = item
            elif state.welcome is not None:
                item = state.welcome
                state.delivery = NarrationDelivery(item, location=state.location)
                state.playing = item
        try:
            if item is None:
                await self._refill(state)
                item = await self._take_next(state, timeout_s)
                if item is None:
                    return None
                async with state.lock:
                    if state.closed:
                        return None
                    state.delivery = NarrationDelivery(item)
                    state.playing = item
            await self._refill(state)
            place = await self.storage.get_place(item.subject_id) if item.lane == Lane.POI else None
            if item.lane == Lane.POI and place is None:
                raise LookupError('Narration place is missing from storage')
            image_url = place.image_url if place else await self.storage.get_area_image_url(item.subject_id)
            state.delivery = NarrationDelivery(item, place, location=state.location, image_url=image_url)
            self._event(state, 'delivery_reserved', delivery=asdict(state.delivery))
            return state.delivery
        except BaseException:
            if item is not None and not state.closed:
                async with state.lock:
                    state.retry_delivery = state.delivery or NarrationDelivery(item)
                    state.delivery = None
                    state.playing = None
                    self._event(state, 'delivery_released', narration_id=item.narration_id)
            raise
        finally:
            state.requesting = False

    async def confirm_delivery(self, session_id: str, narration_id: str):
        state = self._state(session_id)
        async with state.lock:
            delivery = state.delivery
            if delivery is None or delivery.narration.narration_id != narration_id:
                raise ValueError('Unexpected delivery confirmation')
            item = delivery.narration
            state.delivery = None
            state.playing = None
            if item.is_welcome:
                state.welcome_sent = True
                state.welcome = None
            else:
                state.reserved.discard(item.fact_id)
                state.used.add(item.fact_id)
            state.history.append(item)
            self._event(state, 'delivery_confirmed', narration_id=narration_id)
        await self._refill(state)

    async def release_delivery(self, session_id: str, narration_id: str):
        state = self._state(session_id)
        async with state.lock:
            if state.delivery is None or state.delivery.narration.narration_id != narration_id:
                raise ValueError('Unexpected delivery release')
            state.retry_delivery = state.delivery
            state.delivery = None
            state.playing = None
            self._event(state, 'delivery_released', narration_id=narration_id)

    async def next_narration(self, session_id: str, *, timeout_s: float | None=None) -> Narration | None:
        state = self._state(session_id)
        async with state.lock:
            if state.closed:
                return None
            if state.playing or state.requesting:
                raise RuntimeError('Only one receiver/playback is allowed per session')
            state.requesting = True
        try:
            await self._refill(state)
            item = await self._take_next(state, timeout_s)
            async with state.lock:
                if state.closed:
                    return None
                state.playing = item
                if item:
                    self._event(state, 'narration_delivered', narration=asdict(item))
            if item:
                await self._refill(state)
            return item
        finally:
            state.requesting = False

    async def acknowledge(self, session_id: str, narration_id: str, *, completed: bool=True) -> None:
        state = self._state(session_id)
        async with state.lock:
            if state.closed:
                raise RuntimeError('Session closed')
            if not state.playing or state.playing.narration_id != narration_id:
                raise ValueError('Unexpected acknowledgement')
            item = state.playing
            state.playing = None
            if not item.is_welcome:
                state.reserved.discard(item.fact_id)
            if completed:
                if item.is_welcome:
                    state.welcome_sent = True
                    state.welcome = None
                else:
                    state.used.add(item.fact_id)
                state.history.append(item)
            self._event(state, 'playback_acknowledged', narration_id=narration_id, completed=completed)
        await self._refill(state)

    async def close_session(self, session_id: str) -> None:
        if session_id in self._closed_sessions:
            return
        state = self._state(session_id)
        async with state.lock:
            state.closed = True
            state.welcome_ready.set()
            if state.repeat_timer is not None:
                state.repeat_timer.cancel()
                state.repeat_timer = None
            tasks = list(state.tasks.values()) + ([state.research_task] if state.research_task else [])
            for task in tasks:
                task.cancel()
        await state.queue.close()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        state.reserved.clear()
        self._event(state, 'session_closed')
        self._closed_sessions[session_id] = self.diagnostics(session_id)
        self._sessions.pop(session_id, None)
        while len(self._closed_sessions) > self.config.closed_session_cache:
            self._closed_sessions.popitem(last=False)

    async def close(self) -> None:
        self._closed = True
        await asyncio.gather(*(self.close_session(sid) for sid in self._sessions))
        await self.storage.close()
        if self.models:
            await self.models.close()

    def diagnostics(self, session_id):
        if session_id in self._closed_sessions:
            return self._closed_sessions[session_id]
        state = self._state(session_id)
        return diagnostic_value(dict(session_id=session_id, queue_policy='poi_fifo_then_area_fifo', welcome_sent=state.welcome_sent, welcome=state.welcome, delivery=state.delivery, retry_delivery=state.retry_delivery, settings_revision=state.settings_revision, events=list(state.events), queue=asdict(state.queue.state()), used_fact_ids=sorted(state.used), reserved_fact_ids=sorted(state.reserved), failed_fact_ids=sorted(state.failed), history=[asdict(n) for n in state.history], closed=state.closed, model_calls=[c for c in getattr(self.generation, 'calls', []) if c.get('session_id') == session_id]))

    async def knowledge_snapshot(self):
        return await self.storage.snapshot()

