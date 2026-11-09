"""Stable values exchanged between narration stages, independent of providers."""
from dataclasses import dataclass
from enum import Enum
import math


class Lane(str, Enum):
    POI = 'poi'
    AREA = 'area'


class FactKind(str, Enum):
    ATOMIC = 'atomic_fact'
    SOURCE_EXCERPT = 'source_excerpt'


@dataclass(frozen=True)
class Position:
    lat: float
    lon: float
    accuracy_m: float | None = None

    def __post_init__(self):
        if not math.isfinite(self.lat) or not -90 <= self.lat <= 90:
            raise ValueError('Invalid latitude')
        if not math.isfinite(self.lon) or not -180 <= self.lon <= 180:
            raise ValueError('Invalid longitude')
        if self.accuracy_m is not None and (not math.isfinite(self.accuracy_m) or self.accuracy_m < 0):
            raise ValueError('Invalid position accuracy')


@dataclass(frozen=True)
class Preferences:
    description: str = ''
    tags: tuple[str, ...] = ()
    language: str = 'Polish'


@dataclass(frozen=True)
class LocationContext:
    position: Position
    country: str = ''
    region: str = ''
    city: str = ''
    district: str = ''
    neighbourhood: str = ''
    address: str = ''


@dataclass(frozen=True)
class Area:
    area_id: str
    name: str
    kind: str
    parent_id: str | None = None


@dataclass(frozen=True)
class Place:
    place_id: str
    overture_id: str
    name: str
    area_id: str
    position: Position
    category: str = ''
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class FactContext:
    text: str
    observation_id: str | None = None


@dataclass(frozen=True)
class Fact:
    fact_id: str
    subject_id: str
    content: str
    topic: str
    subtopic: str = ''
    tags: tuple[str, ...] = ()
    contexts: tuple[FactContext, ...] = ()
    kind: FactKind = FactKind.ATOMIC
    source_ids: tuple[str, ...] = ()
    embedding: tuple[float, ...] = ()
    embedding_model: str = ''


@dataclass(frozen=True)
class Narration:
    narration_id: str
    fact_id: str
    subject_id: str
    lane: Lane
    text: str


@dataclass(frozen=True)
class NarrationDelivery:
    """Reserved fragment, actual POI metadata, and latest request location."""
    narration: Narration
    place: Place | None = None
    location: LocationContext | None = None


@dataclass(frozen=True)
class Session:
    session_id: str
    preferences: Preferences


@dataclass(frozen=True)
class StepDescription:
    name: str
    description: str
    background: bool = False
