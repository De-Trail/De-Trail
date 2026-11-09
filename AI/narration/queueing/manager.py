"""One ready slot per lane with completion FIFO and GPS-independent waiting."""
import asyncio
import math
from narration.domain import Lane
from narration.queueing.config import QueueConfig
from narration.queueing.domain import QueueState, ReadyNarration

class QueueManager:

    def __init__(self, config=None):
        self.config = config or QueueConfig()
        self._condition = asyncio.Condition()
        self._items = []
        self._sequence = 0
        self._closed = False
        self._seen = set()

    async def enqueue(self, narration):
        if narration.lane not in (Lane.POI, Lane.AREA):
            raise ValueError('Unknown narration lane')
        async with self._condition:
            if self._closed:
                raise RuntimeError('Queue closed')
            if narration.narration_id in self._seen:
                raise ValueError('Duplicate narration ID')
            if sum((i.narration.lane == narration.lane for i in self._items)) >= self.config.ready_per_lane:
                raise RuntimeError('Lane buffer full')
            self._sequence += 1
            self._items.append(ReadyNarration(narration, self._sequence))
            self._seen.add(narration.narration_id)
            self._condition.notify_all()

    def state(self):
        return QueueState(tuple(sorted(self._items, key=lambda i: (self.config.lane_priority.index(i.narration.lane), i.ready_sequence))), self._closed)

    async def next_narration(self, *, timeout_s=None):
        if timeout_s is not None and (not math.isfinite(timeout_s) or timeout_s < 0):
            raise ValueError('Invalid wait timeout')
        async with self._condition:
            if not self._items and (not self._closed):
                if timeout_s == 0:
                    return None
                try:
                    wait = self._condition.wait_for(lambda: bool(self._items) or self._closed)
                    if timeout_s is None:
                        await wait
                    else:
                        await asyncio.wait_for(wait, timeout_s)
                except asyncio.TimeoutError:
                    return None
            if self._closed:
                return None
            item = self.state().ready[0]
            self._items.remove(item)
            return item.narration

    async def close(self):
        async with self._condition:
            self._closed = True
            self._condition.notify_all()
