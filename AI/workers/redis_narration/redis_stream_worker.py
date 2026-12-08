"""Async Redis reader. Network/model work runs in independent bounded session jobs."""
import asyncio
import logging
import json
import os
import time
import signal
from pathlib import Path
import redis.asyncio as redis
from workers.redis_narration.config import RedisWorkerConfig

logger = logging.getLogger(__name__)

class RedisStreamWorker:
    def __init__(self, manager, *, client=None, config=None):
        self.manager = manager
        self.config = config or RedisWorkerConfig()
        self.client = client if client is not None else manager.client
        self.last_id = self.config.start_id

    def _heartbeat(self):
        if not self.config.heartbeat_path:
            return
        target = Path(self.config.heartbeat_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(dict(pid=os.getpid(), timestamp=time.time())), encoding='utf-8')
        os.replace(temporary, target)

    async def _cleanup_loop(self):
        while True:
            await asyncio.sleep(self.manager.config.cleanup_interval_s)
            try:
                await self.manager.cleanup()
            except Exception:
                logger.exception('Session cleanup failed')

    async def run_async(self):
        cleanup = asyncio.create_task(self._cleanup_loop())
        loop = asyncio.get_running_loop()
        signal_handler = False
        try:
            try:
                loop.add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
                signal_handler = True
            except (NotImplementedError, RuntimeError):
                pass  # Windows uses Ctrl+C; Unix containers receive SIGTERM.
            await self.manager.open()
            # '$' is resolved once. Reusing it after an empty read can skip events.
            while True:
                try:
                    if self.last_id == '$':
                        latest = await self.client.xrevrange(self.config.stream_key, count=1)
                        self.last_id = latest[0][0] if latest else '0-0'
                    batches = await self.client.xread({self.config.stream_key:self.last_id},
                        count=self.config.count, block=self.config.block_ms)
                    self._heartbeat()
                    for _, entries in batches:
                        for entry_id, payload in entries:
                            try:
                                await self.manager.submit(entry_id, payload)
                            except Exception:
                                logger.exception('Stream event failed: %s', entry_id)
                            finally:
                                self.last_id = entry_id
                except (redis.ConnectionError, redis.TimeoutError):
                    logger.exception('Redis connection failed; reconnecting')
                    await asyncio.sleep(2)
        finally:
            if signal_handler:
                loop.remove_signal_handler(signal.SIGTERM)
            cleanup.cancel()
            await asyncio.gather(cleanup, return_exceptions=True)
            shutdown = asyncio.create_task(self.manager.close())
            try:
                try:
                    await asyncio.wait_for(asyncio.shield(shutdown), self.manager.config.shutdown_timeout_s)
                except asyncio.TimeoutError:
                    logger.warning('Waiting for synchronous provider calls before closing storage')
                    await shutdown
            finally:
                await self.client.aclose()

    def run(self):
        try:
            asyncio.run(self.run_async())
        except (KeyboardInterrupt, asyncio.CancelledError):
            logger.info('AI worker stopped')
