"""Area route points use request GPS and existing geocoding, never catalog writes."""
import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import patch
from narration.domain import LocationContext, Position, Narration, NarrationDelivery, Lane, Preferences
from narration.geocoding.manager import GeocodingManager
from workers.redis_narration.output_mapper import OutputMapper
from narration.tests.test_pipeline import make_manager, seed


def test_reverse_geocoding_keeps_address_and_cache_does_not_repeat_request():
    async def run():
        response=SimpleNamespace(raw={'address':dict(country='Poland',city='City',
            neighbourhood='District',road='Example Street',house_number='12')})
        with patch('geopy.geocoders.Nominatim') as provider:
            provider.return_value.reverse.return_value=response
            manager=GeocodingManager()
            first=await manager.resolve(Position(51,17))
            second=await manager.resolve(Position(51.00001,17.00001))
            assert first.location.address=='Example Street 12'
            assert second.location.address==first.location.address
            assert second.location.position==Position(51.00001,17.00001)
            assert second.cache_hit
            provider.return_value.reverse.assert_called_once()
    asyncio.run(run())


def test_area_route_point_name_fallbacks_and_exact_wire_fields():
    mapper=OutputMapper()
    position=Position(51.12,17.04)
    for location, expected in (
        (LocationContext(position,city='City',district='District',neighbourhood='Estate',address='Street 12'), 'Estate'),
        (LocationContext(position,city='City',district='District'), 'District'),
        (LocationContext(position,city='City'), 'City'),
        (LocationContext(position,neighbourhood='  ',district=' District '), 'District'),
        (LocationContext(position,region='Region',country='Country'), 'Region'),
        (LocationContext(position,country='Country'), 'Country'),
        (LocationContext(position,address='Street 12'), '51.12000, 17.04000'),
        (LocationContext(position), '51.12000, 17.04000')):
        identifier=str(uuid.uuid4())
        delivery=NarrationDelivery(Narration(identifier,'fact','area',Lane.AREA,'Text'),location=location)
        pois,narration=mapper.delivery(delivery)
        row=pois['data'][0]
        assert set(row)=={'name','desc','photos','lat','lng'}
        assert row['name']==row['desc']==expected
        assert (row['lat'],row['lng'])==(position.lat,position.lon)
        assert row['photos']==[mapper.config.mock_image_url]
        assert pois['narration_id']==narration['narration_id']==identifier


def test_ready_area_uses_latest_request_position_and_does_not_create_place(tmp_path):
    async def run():
        manager=make_manager(tmp_path/'knowledge.json');await seed(manager)
        manager.geocoding.resolver=lambda p:LocationContext(p,country='Poland',city='City',address='Current Street 9')
        session=await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id,Position(51,17))
        await manager.wait_for_preparation(session.session_id)
        latest=Position(51.01,17)
        await manager.update_position(session.session_id,latest)
        # The buffered actual POI still retains the object's own position.
        poi=await manager.reserve_next_narration(session.session_id,timeout_s=2)
        assert poi.narration.lane==Lane.POI
        assert OutputMapper().delivery(poi)[0]['data'][0]['lat']==51
        await manager.confirm_delivery(session.session_id,poi.narration.narration_id)
        area=await manager.reserve_next_narration(session.session_id,timeout_s=2)
        assert area.narration.lane==Lane.AREA
        row=OutputMapper().delivery(area)[0]['data'][0]
        assert row['lat']==latest.lat
        assert row['name']=='City'
        assert len((await manager.knowledge_snapshot())['places'])==1
        await manager.confirm_delivery(session.session_id,area.narration.narration_id)
        await manager.close()
    asyncio.run(run())
