import asyncio
import struct
from dataclasses import replace
import pytest
from narration.domain import LocationContext, Position, Preferences
from narration.discovery.manager import DiscoveryManager
from narration.discovery.domain import DiscoveryRequest
from narration.discovery.config import DiscoveryConfig
from narration.tests.test_pipeline import make_manager

class Catalog:
    def __init__(self): self.calls=0
    def iter_rows(self,location,**kwargs):
        self.calls+=1
        yield dict(id='museum', names={'primary':'Museum'},
            geometry=struct.pack('<BIdd',1,1,location.lon,location.lat),
            taxonomy={'primary':'museum','hierarchy':['museum']})
        yield dict(id='invalid',names={})


def test_discovery_normalizes_saves_and_caches_without_model_research(tmp_path):
    async def run():
        pipeline=make_manager(tmp_path/'store.json');await pipeline.storage.open()
        catalog=Catalog();discovery=DiscoveryManager(pipeline.storage,catalog=catalog)
        request=DiscoveryRequest(LocationContext(Position(51,17),country='Poland',city='City'),Preferences())
        result=await discovery.discover(request)
        assert result.places[0].name=='Museum'
        assert await pipeline.storage.get_place(result.places[0].place_id)==result.places[0]
        assert any(r['reason']=='missing_id_name_or_point' for r in result.observations)
        assert (await discovery.discover(request)).cache_hit
        assert catalog.calls==1
        assert not pipeline.generation.calls
        await pipeline.close()
    asyncio.run(run())


def test_catalog_failure_is_not_reported_as_empty_success(tmp_path):
    class Broken:
        def iter_rows(self,*args,**kwargs): raise ConnectionError('Catalog unavailable')
    async def run():
        pipeline=make_manager(tmp_path/'store.json');await pipeline.storage.open()
        manager=DiscoveryManager(pipeline.storage,catalog=Broken())
        request=DiscoveryRequest(LocationContext(Position(51,17),country='Poland',city='City'),Preferences())
        with pytest.raises(ConnectionError): await manager.discover(request)
        await pipeline.close()
    asyncio.run(run())


class FixedCatalog:
    def __init__(self):
        self.calls = []

    def iter_rows(self, location, *, radius_m):
        self.calls.append(radius_m)
        for identifier, lat, family in (
            ('museum', 51.0, 'museum'), ('park', 51.02, 'park'),
            ('far', 51.08, 'monument'),
        ):
            yield dict(id=identifier, names={'primary': identifier},
                       geometry=struct.pack('<BIdd', 1, 1, 17, lat),
                       taxonomy={'primary': family, 'hierarchy': [family]})


def request_at(lat):
    return DiscoveryRequest(LocationContext(Position(lat,17),country='Poland',city='City'), Preferences())


def test_area_cache_reuses_candidates_and_reselects_after_movement(tmp_path):
    async def run():
        pipeline = make_manager(tmp_path/'store.json')
        await pipeline.storage.open()
        catalog = FixedCatalog()
        discovery = DiscoveryManager(pipeline.storage, catalog=catalog)
        first = await discovery.discover(request_at(51))
        second = await discovery.discover(request_at(51.015))
        assert [p.overture_id for p in first.places] == ['museum']
        assert [p.overture_id for p in second.places] == ['park']
        assert not first.cache_hit and second.cache_hit
        assert catalog.calls == [5000]
        assert second.cache_info.candidate_count == 2 and second.cache_info.in_radius_count == 1
        await pipeline.close()
    asyncio.run(run())


def test_cache_refreshes_outside_coverage_and_after_expiry(tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace
    clock = [100.0]
    monkeypatch.setattr('narration.discovery.manager.time',
                        SimpleNamespace(monotonic=lambda: clock[0], perf_counter=time.perf_counter))
    async def run():
        pipeline = make_manager(tmp_path/'store.json')
        await pipeline.storage.open()
        catalog = FixedCatalog()
        discovery = DiscoveryManager(pipeline.storage, catalog=catalog)
        await discovery.discover(request_at(51))
        moved = await discovery.discover(request_at(51.04))
        assert not moved.cache_hit and catalog.calls == [5000,5000]
        assert (await discovery.discover(request_at(51.04))).cache_hit
        clock[0] += discovery.config.cache_ttl_s + 1
        assert not (await discovery.discover(request_at(51.04))).cache_hit
        assert catalog.calls == [5000,5000,5000]
        await pipeline.close()
    asyncio.run(run())


def test_large_fetch_never_leaks_distant_places_or_caches_incomplete_reads(tmp_path):
    from narration.geocoding.distance import _distance_m
    with pytest.raises(ValueError, match='fetch radius'):
        DiscoveryConfig(fetch_radius_m=1000)
    async def run():
        pipeline = make_manager(tmp_path/'store.json')
        await pipeline.storage.open()
        discovery = DiscoveryManager(pipeline.storage, catalog=FixedCatalog())
        for lat in (51,51.015,51.03):
            result = await discovery.discover(request_at(lat))
            assert all(_distance_m(lat,17,p.position.lat,p.position.lon) <= 1200 for p in result.places)
            assert len(result.places) <= 5
        limited = DiscoveryManager(pipeline.storage,
            config=replace(DiscoveryConfig(),max_catalog_rows=1), catalog=FixedCatalog())
        with pytest.raises(ValueError, match='budget exhausted'):
            await limited.discover(request_at(51))
        assert not limited._cache
        await pipeline.close()
    asyncio.run(run())
