from dataclasses import dataclass
from narration.domain import Lane

@dataclass(frozen=True)
class QueueConfig:
    lane_priority: tuple[Lane, ...] = (Lane.POI, Lane.AREA)
    ready_per_lane: int = 1

    def __post_init__(self):
        if self.lane_priority != (Lane.POI, Lane.AREA) or self.ready_per_lane != 1:
            raise ValueError('The initial policy is POI FIFO then area FIFO, one ready item per lane')
