"""Cache complete catalog areas and select nearby POIs for each request."""
import asyncio
import time
from collections import OrderedDict

from narration.domain import Place, Position
from narration.discovery.config import DiscoveryConfig
from narration.discovery.domain import (
    DiscoveryCacheEntry, DiscoveryCacheInfo, DiscoveryRequest, DiscoveryResult,
)
from narration.geocoding.distance import _distance_m
from narration.geocoding.provider_domain import LocationContext
from narration.research.poi.overture import OverturePoiCatalog
from narration.research.poi.catalog import collect_candidates
from narration.research.poi.selection import select_poi_observations
from narration.research.poi.selection_config import PoiResearchConfig
from narration.storage.steps import StorageStep


class DiscoveryManager:
    def __init__(self, storage: StorageStep, config=None, *, catalog=None):
        self.storage = storage
        self.config = config or DiscoveryConfig()
        self.catalog = catalog or OverturePoiCatalog()
        self._cache: OrderedDict[tuple[float, float], DiscoveryCacheEntry] = OrderedDict()
        self._lock = asyncio.Lock()

    def _cached_area(self, position: Position) -> DiscoveryCacheEntry | None:
        now = time.monotonic()
        for key, entry in list(self._cache.items()):
            if now - entry.fetched_at >= self.config.cache_ttl_s:
                del self._cache[key]
        for key in reversed(self._cache):
            entry = self._cache[key]
            distance = _distance_m(position.lat, position.lon, entry.center.lat, entry.center.lon)
            if distance + self.config.radius_m <= entry.radius_m:
                self._cache.move_to_end(key)
                return entry
        return None

    async def _fetch_area(self, location) -> DiscoveryCacheEntry:
        c = self.config
        provider_location = LocationContext(lat=location.position.lat, lon=location.position.lon,
            country=location.country, region=location.region, city=location.city,
            district=location.district, neighbourhood=location.neighbourhood)
        started = time.perf_counter()

        def read():
            return collect_candidates(self.catalog, provider_location,
                                      radius_m=c.fetch_radius_m, max_rows=c.max_catalog_rows)

        candidates, observations = await asyncio.wait_for(asyncio.to_thread(read), c.timeout_s)
        entry = DiscoveryCacheEntry(location.position, c.fetch_radius_m, time.monotonic(),
            time.perf_counter() - started, candidates, tuple(observations))
        # Only a completed read establishes coverage; exceptions never populate the cache.
        key = (location.position.lat, location.position.lon)
        self._cache[key] = entry
        self._cache.move_to_end(key)
        while len(self._cache) > c.cache_size:
            self._cache.popitem(last=False)
        return entry

    def _select(self, entry: DiscoveryCacheEntry, position: Position):
        c = self.config
        observations = []
        outside_fetch = []
        in_radius = 0
        for original in entry.observations:
            row = dict(original)
            if row['status'] == 'eligible':
                candidate = entry.candidates[row['overture_id']]
                # Keep full precision for the radius check, including boundary points.
                distance = _distance_m(position.lat, position.lon, candidate['lat'], candidate['lon'])
                row['distance_m'] = distance
                row['distance_reference'] = 'request_position'
                if distance <= c.radius_m:
                    in_radius += 1
            elif row.get('reason') == 'outside_radius':
                row.update(reason='outside_fetch_radius', distance_reference='cache_center')
                outside_fetch.append(row)
                continue
            observations.append(row)
        selection = select_poi_observations(observations, PoiResearchConfig(
            radius_m=c.radius_m, max_catalog_rows=c.max_catalog_rows,
            max_shortlist_pois=c.shortlist_size, max_selected_pois=c.limit,
            max_per_category_family=c.max_per_category_family,
            reserved_medium_slots=min(1, c.limit - 1)))
        places = tuple(Place(row['place_id'], row['overture_id'], row['name'], '',
            Position(row['lat'], row['lon']), row['category'], tuple(row['aliases']))
            for identifier in selection.selected_ids for row in (entry.candidates[identifier],))
        return places, tuple(selection.observations + outside_fetch), in_radius

    async def discover(self, request: DiscoveryRequest) -> DiscoveryResult:
        location = request.location
        async with self._lock:
            entry = self._cached_area(location.position)
            cache_hit = entry is not None
            if entry is None:
                entry = await self._fetch_area(location)
            places, observations, in_radius = self._select(entry, location.position)
            if places:
                # Reload current metadata instead of caching a stale mock image URL.
                places = await self.storage.save_places(location, places)
            info = DiscoveryCacheInfo(entry.center, entry.radius_m,
                max(0, time.monotonic() - entry.fetched_at), len(entry.candidates),
                in_radius, entry.fetch_seconds)
            return DiscoveryResult(places, observations, cache_hit, info)
