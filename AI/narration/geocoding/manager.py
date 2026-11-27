"""Administrative reverse geocoding with a bounded process cache."""
import asyncio
import time
from collections import OrderedDict
from dataclasses import replace
from narration.domain import LocationContext
from narration.geocoding.config import GeocodingConfig
from narration.geocoding.domain import GeocodingResult

class GeocodingManager:

    def __init__(self, config=None, *, resolver=None, user_agent='TourGuide/1.0'):
        self.config = config or GeocodingConfig()
        self.resolver = resolver
        self.user_agent = user_agent
        self._cache = OrderedDict()
        self._lock = asyncio.Lock()
        self._last = 0

    async def resolve(self, position):
        key = (round(position.lat, 4), round(position.lon, 4), self.config.language_tag)
        async with self._lock:
            if key in self._cache:
                result = self._cache[key]
                self._cache.move_to_end(key)
                return GeocodingResult(replace(result, position=position), 'cache', True)
            if self.resolver:
                result = await asyncio.to_thread(self.resolver, position)
            else:
                from geopy.geocoders import Nominatim
                wait = max(0, self.config.min_request_interval_s - (time.monotonic() - self._last))
                if wait:
                    await asyncio.sleep(wait)
                client = Nominatim(user_agent=self.user_agent)
                raw = await asyncio.to_thread(client.reverse, (position.lat, position.lon), language=self.config.language_tag, timeout=self.config.timeout_s, zoom=self.config.zoom)
                self._last = time.monotonic()
                address = (raw.raw if raw else {}).get('address', {})

                def first(*keys):
                    return next((str(address[k]) for k in keys if address.get(k)), '')
                street = first('road', 'pedestrian', 'residential', 'footway', 'path', 'square')
                address_label = ' '.join(filter(None, (street, first('house_number')))) if street else ''
                result = LocationContext(position, first('country'), first('state', 'region'), first('city', 'town', 'village', 'municipality'), first('city_district', 'borough'), first('neighbourhood', 'quarter', 'suburb'), address=address_label)
            self._cache[key] = result
            while len(self._cache) > self.config.cache_size:
                self._cache.popitem(last=False)
            return GeocodingResult(replace(result, position=position), 'resolver' if self.resolver else 'nominatim')
