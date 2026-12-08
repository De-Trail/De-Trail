"""Stream Overture Places in a small research area for POI discovery."""

from __future__ import annotations

import math
from typing import Callable, Iterator

from narration.geocoding.provider_domain import LocationContext


class OverturePoiCatalog:
    def __init__(self, record_reader: Callable | None = None):
        self.record_reader = record_reader

    def iter_rows(self, location: LocationContext, *, radius_m: int) -> Iterator[dict]:
        reader_factory = self.record_reader
        if reader_factory is None:
            try:
                from overturemaps import record_batch_reader
            except ImportError as exc:
                raise RuntimeError("Install overturemaps to discover POIs") from exc
            reader_factory = record_batch_reader
        lat_offset = radius_m / 111_000
        lon_offset = radius_m / (111_000 * max(0.1, math.cos(math.radians(location.lat))))
        bbox = (location.lon - lon_offset, location.lat - lat_offset,
                location.lon + lon_offset, location.lat + lat_offset)
        reader = reader_factory("place", bbox=bbox)
        if reader is None:
            return
        for batch in reader:
            for row in batch.to_pylist():
                yield row
