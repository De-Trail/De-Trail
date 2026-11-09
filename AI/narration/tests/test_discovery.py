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
