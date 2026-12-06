"""Async transport API: bounded jobs, latest planner request, reserved delivery."""
import asyncio
import json
import logging
import sqlite3
import time
import uuid
from collections import deque
from dataclasses import asdict
from workers.redis_narration.config import IntegrationConfig, RedisWorkerConfig
from workers.redis_narration.input_mapper import InputMapper
from workers.redis_narration.output_mapper import OutputMapper
from workers.redis_narration.session_registry import SessionRegistry

logger = logging.getLogger(__name__)

class RedisNarrationManager:
    def __init__(self, pipeline, client, *, config=None, stream_config=None, demo_cache=None, record_demo=False):
        self.pipeline, self.client = pipeline, client
        self.config = config or IntegrationConfig()
        self.stream_config = stream_config or RedisWorkerConfig()
        self.input = InputMapper(self.config)
        self.output = OutputMapper(self.config)
        self.registry = SessionRegistry(pipeline)
        self.demo_cache = demo_cache
        self.record_demo = record_demo
        self._slots = asyncio.Semaphore(self.config.max_concurrent_requests)
        self.jobs = {}
        self._pending_plans = {}
        self._versions = {}
        self._closed = False
        self.events = deque(maxlen=self.config.diagnostic_events)

    async def open(self):
        """Initialize storage and optionally warm the encoder before serving requests."""
        storage = getattr(self.pipeline, 'storage', None)
        if storage is not None:
            await storage.open()
        models = getattr(self.pipeline, 'models', None)
        if models is not None and self.config.warm_encoder_on_start:
            logger.info('Loading the local embedding encoder before accepting requests')
            await models.encode(('startup readiness',))
            if models.dimensions != self.pipeline.config.models.embedding_dimensions:
                raise ValueError('Encoder dimensions do not match the configured knowledge vectors')
        logger.info('AI pipeline initialized; waiting for Redis requests')

    def event(self, name, **data):
        self.events.append(dict(time=time.time(), event=name, **data))

    async def publish(self, session_id, message):
        channel = self.stream_config.pubsub_prefix + session_id
        async with asyncio.timeout(self.config.publish_timeout_s):
            receivers = await self.client.publish(channel, json.dumps(message, ensure_ascii=False))
            if receivers == 0:
                raise ConnectionError('No subscriber is available for the session channel')
        self.event('published', session_id=session_id, message=message)

    async def _replay_demo(self, request) -> bool:
        session_id = request.session_id
        covered, cached = await asyncio.to_thread(self.demo_cache.lookup, session_id, request.position)
        if not covered:
            logger.info('Demo cache miss session_id=%s', session_id)
            return False
        if cached is not None:
            identifier = str(uuid.uuid4())
            for message in cached.messages:
                await self.publish(session_id, {**message, 'narration_id': identifier})
            await asyncio.to_thread(self.demo_cache.mark_published, session_id, cached.id)
            logger.info('Demo cache hit session_id=%s clip_id=%d', session_id, cached.id)
        return True

    async def submit(self, entry_id, payload):
        if self._closed:
            return
        try:
            # Parse the mode before scheduling. Do not coerce the string "false" with bool().
            mapped = self.input.map(payload)
        except Exception:
            logger.exception('Invalid AI stream event %s', entry_id)
            session_id = payload.get('session_id')
            if isinstance(session_id, str) and session_id:
                await self.publish(session_id, self.output.error('Invalid AI request.'))
            return
        key = (mapped.session_id, mapped.narration)
        if not mapped.narration:
            self._versions[mapped.session_id] = self._versions.get(mapped.session_id, 0) + 1
        if key in self.jobs:
            if not mapped.narration:
                self._pending_plans[key] = (entry_id, payload, self._versions[mapped.session_id])
            self.event('coalesced', session_id=mapped.session_id, narration=mapped.narration)
            return
        if len(self.jobs) >= self.config.max_pending_requests:
            if not mapped.narration:
                self._versions.pop(mapped.session_id, None)
            await self.publish(mapped.session_id, self.output.error('AI is busy. Please try again.'))
            return
        version = None if mapped.narration else self._versions[mapped.session_id]
        self.jobs[key] = asyncio.create_task(self._run(key, entry_id, payload, version))

    async def _run(self, key, entry_id, payload, version):
        try:
            while True:
                await self.handle(entry_id, payload, planning_version=version)
                pending = self._pending_plans.pop(key, None)
                if not pending:
                    break
                entry_id, payload, version = pending
        finally:
            self.jobs.pop(key, None)

    async def handle(self, entry_id, payload, *, planning_version=None):
        """Also usable directly by the diagnostic notebook without a stream reader."""
        session_id = str(payload.get('session_id') or '')
        state = None
        delivery = None
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self.config.request_timeout_s):
                async with self._slots:
                    if self.demo_cache is not None and not self.record_demo:
                        route = self.input.map(payload)
                        if route.narration and await self._replay_demo(route):
                            return
                    prefs_raw, settings_raw = await asyncio.gather(
                        self.client.get(self.stream_config.pref_cache + session_id),
                        self.client.get(self.config.narration_cache + session_id))
                    request = self.input.map(payload, json.loads(prefs_raw) if prefs_raw else {},
                                             json.loads(settings_raw) if settings_raw else {})
                    self.event('mapped', entry_id=entry_id, session_id=session_id,
                               preferences=request.preferences.__dict__, position=request.position.__dict__,
                               narration=request.narration)
                    state = await self.registry.get(session_id, request.preferences)
                    logger.info('AI request mapped entry_id=%s session_id=%s pipeline_session_id=%s narration=%s',
                                entry_id,session_id,state.internal_id,request.narration)
                    async with state.lock:
                        await self.pipeline.update_preferences(state.internal_id, request.preferences)
                        if request.narration:
                            await self.pipeline.update_position(state.internal_id, request.position)
                            logger.info('Waiting for narration entry_id=%s session_id=%s pipeline_session_id=%s timeout_s=%.1f',
                                        entry_id,session_id,state.internal_id,self.config.narration_wait_s)
                            delivery = await self.pipeline.reserve_next_narration(state.internal_id,
                                                    timeout_s=self.config.narration_wait_s)
                            if delivery is None:
                                logger.warning('Narration wait finished without a fragment entry_id=%s session_id=%s pipeline_session_id=%s request_seconds=%.3f',
                                    entry_id,session_id,state.internal_id,time.perf_counter()-started)
                                raise TimeoutError('No narration is ready')
                            messages = self.output.delivery(delivery)
                            for message in messages:
                                await self.publish(session_id, message)
                            narration = delivery.narration
                            await self.pipeline.confirm_delivery(state.internal_id, narration.narration_id)
                            delivery = None
                            if self.demo_cache is not None and not narration.is_welcome:
                                try:
                                    await asyncio.to_thread(
                                        self.demo_cache.save_published, request.position, messages,
                                        session_id=None if self.record_demo else session_id,
                                    )
                                except sqlite3.Error:
                                    logger.exception('Could not save demo narration session_id=%s', session_id)
                        else:
                            result = await self.pipeline.discover_places(request.position, request.preferences)
                            self.event('discovery', session_id=session_id, places=[p.__dict__ for p in result.places],
                                       observations=result.observations, cache_hit=result.cache_hit,
                                       cache_info=asdict(result.cache_info) if getattr(result, 'cache_info', None) else None)
                            if planning_version is None or self._versions.get(session_id, 0) == planning_version:
                                await self.publish(session_id, self.output.pois(result.places))
                            else:
                                self.event('stale_plan_discarded', session_id=session_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('AI request failed entry_id=%s session_id=%s pipeline_session_id=%s',
                             entry_id,session_id,state.internal_id if state else None)
            if session_id and (planning_version is None or self._versions.get(session_id,0) == planning_version):
                try:
                    await self.publish(session_id, self.output.error('Unable to prepare narration or places. Please try again.'))
                except Exception:
                    logger.exception('Could not publish AI error')
        finally:
            if delivery is not None and state is not None:
                await self.pipeline.release_delivery(state.internal_id, delivery.narration.narration_id)
            if state is not None:
                state.last_activity = time.monotonic()
            self.event('request_finished', entry_id=entry_id, session_id=session_id,
                       seconds=time.perf_counter()-started)

    async def wait_idle(self):
        while self.jobs:
            await asyncio.gather(*list(self.jobs.values()))

    async def cleanup(self):
        now = time.monotonic()
        for external_id, state in list(self.registry.sessions.items()):
            if any(key[0] == external_id for key in self.jobs) or state.lock.locked():
                continue
            exists = await self.client.get(self.config.session_meta_prefix + external_id + ':meta')
            state.missing_since = None if exists else (state.missing_since or now)
            if any(key[0] == external_id for key in self.jobs) or state.lock.locked():
                continue
            expired = now-state.last_activity >= self.config.session_idle_s
            missing = state.missing_since is not None and now-state.missing_since >= self.config.reconnect_grace_s
            if expired or missing:
                await self.registry.remove(external_id)
                self._versions.pop(external_id, None)
                self.event('session_removed', session_id=external_id)

    async def close(self):
        self._closed = True
        tasks = list(self.jobs.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await self.pipeline.close()
