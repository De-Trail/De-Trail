"""Catalog-only discovery: no model, web research, or narration dependency."""
import asyncio
from narration.storage.steps import StorageStep
import time
from collections import OrderedDict
from dataclasses import replace
from narration.domain import Place, Position
from narration.discovery.config import DiscoveryConfig
from narration.discovery.domain import DiscoveryResult
from narration.geocoding.provider_domain import LocationContext
from narration.research.poi.overture import OverturePoiCatalog
from narration.research.poi.catalog import collect_candidates
from narration.research.poi.selection import select_poi_observations
from narration.research.poi.selection_config import PoiResearchConfig

class DiscoveryManager:
    def __init__(self, storage: StorageStep, config=None, *, catalog=None):
        self.storage = storage
        self.config = config or DiscoveryConfig()
        self.catalog = catalog or OverturePoiCatalog()
        self._cache = OrderedDict()
        self._lock = asyncio.Lock()

    async def discover(self, request):
        c = self.config
        location = request.location
        # Exact coordinate keys prevent a cache hit from moving the requested radius.
        key = (location.position.lat, location.position.lon, location.country, location.city)
        async with self._lock:
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] < c.cache_ttl_s:
                self._cache.move_to_end(key)
                return replace(cached[1], cache_hit=True)
            provider_location = LocationContext(lat=location.position.lat, lon=location.position.lon,
                country=location.country, region=location.region, city=location.city,
                district=location.district, neighbourhood=location.neighbourhood)
            def read():
                candidates, observations = collect_candidates(self.catalog, provider_location,
                    radius_m=c.radius_m, max_rows=c.max_catalog_rows)
                selection = select_poi_observations(observations, PoiResearchConfig(
                    radius_m=c.radius_m, max_catalog_rows=c.max_catalog_rows,
                    max_shortlist_pois=c.shortlist_size, max_selected_pois=c.limit,
                    max_per_category_family=c.max_per_category_family,
                    reserved_medium_slots=min(1, c.limit - 1)))
                places = tuple(Place(row['place_id'], row['overture_id'], row['name'], '',
                    Position(row['lat'], row['lon']), row['category'], tuple(row['aliases']))
                    for identifier in selection.selected_ids for row in (candidates[identifier],))
                return places, tuple(selection.observations)
            places, observations = await asyncio.wait_for(asyncio.to_thread(read), c.timeout_s)
            if places:
                places = await self.storage.save_places(location, places)
            result = DiscoveryResult(places, observations)
            self._cache[key] = (time.monotonic(), result)
            while len(self._cache) > c.cache_size:
                self._cache.popitem(last=False)
            return result
