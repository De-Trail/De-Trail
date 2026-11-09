"""Private mutable state; callers receive immutable Session and Narration values."""
import asyncio
from collections import deque
from dataclasses import dataclass, field
from narration.domain import Session, Narration, LocationContext, NarrationDelivery
from narration.queueing.manager import QueueManager

@dataclass
class SessionRuntime:
    session: Session
    queue: QueueManager
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    location: LocationContext | None = None
    revision: int = 0
    material_revision: int = 0
    tasks: dict = field(default_factory=dict)
    research_task: asyncio.Task | None = None
    research_key: tuple | None = None
    research_origin: object | None = None
    research_pending: LocationContext | None = None
    used: set = field(default_factory=set)
    reserved: set = field(default_factory=set)
    failed: set = field(default_factory=set)
    playing: Narration | None = None
    history: deque = field(default_factory=deque)
    events: deque = field(default_factory=deque)
    delivery: NarrationDelivery | None = None
    retry_delivery: NarrationDelivery | None = None
    settings_revision: int = 0
    requesting: bool = False
    closed: bool = False
