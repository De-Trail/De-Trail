"""Pipeline map and decisions shared by the application manager."""
from narration.domain import StepDescription

STEPS = (
    StepDescription('discovery', 'Discover planner POIs without research or narration.'),
    StepDescription('geocoding', 'Resolve GPS into administrative context.'),
    StepDescription('research', 'Collect Wikipedia, area-web and Overture-POI knowledge.', background=True),
    StepDescription('storage', 'Persist sources, excerpts, canonical facts and contexts.', background=True),
    StepDescription('retrieval', 'Select unused material using location and preferences.'),
    StepDescription('generation', 'Generate one self-contained narration per fact.', background=True),
    StepDescription('queueing', 'Transmit completed POI fragments FIFO, then area FIFO.'),
)

# Research can improve storage while narration reads already available knowledge.
BACKGROUND_PATH = ('geocoding', 'research', 'storage')
NARRATION_PATH = ('geocoding', 'retrieval', 'generation', 'queueing')

def research_context_key(location):
    return tuple(getattr(location,key) for key in ('country','region','city','district','neighbourhood'))

def moved_beyond_research_coverage(position,origin,radius_m):
    from narration.geocoding.distance import _distance_m
    return origin is None or _distance_m(position.lat,position.lon,origin.lat,origin.lon)>=radius_m/2

def diagnostic_value(value):
    """Return a detached JSON-compatible tree, including set-valued session types."""
    from dataclasses import is_dataclass,asdict
    from enum import Enum
    if is_dataclass(value): return diagnostic_value(asdict(value))
    if isinstance(value,Enum): return value.value
    if isinstance(value,dict): return {str(k):diagnostic_value(v) for k,v in value.items()}
    if isinstance(value,(set,frozenset)): return [diagnostic_value(v) for v in sorted(value,key=str)]
    if isinstance(value,(tuple,list)): return [diagnostic_value(v) for v in value]
    return value
