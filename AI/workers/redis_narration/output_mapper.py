"""Existing wire contract: actual POIs or an area narration's delivery position."""
import uuid
from narration.domain import Lane
from workers.redis_narration.config import IntegrationConfig

class OutputMapper:
    def __init__(self, config=None):
        self.config = config or IntegrationConfig()

    def _point(self, name, position, image_url=''):
        return dict(name=name, desc=name, photos=[image_url or self.config.mock_image_url],
                    lat=position.lat, lng=position.lon)

    def pois(self, places, narration_id=None):
        identifier = str(uuid.UUID(narration_id)) if narration_id else str(uuid.uuid4())
        return dict(type='pois', narration_id=identifier,
                    data=[self._point(p.name, p.position, p.image_url) for p in places])

    @staticmethod
    def _route_point_name(location):
        # Prefer the address already obtained by reverse geocoding. This method
        # never calls a geocoder and never claims to identify a catalog POI.
        parts = [location.address, location.neighbourhood or location.district, location.city]
        label = ' — '.join(dict.fromkeys(part.strip() for part in parts if part.strip()))
        return label or location.region or location.country or (
            f'{location.position.lat:.5f}, {location.position.lon:.5f}')

    def delivery(self, delivery):
        narration = delivery.narration
        identifier = str(uuid.UUID(narration.narration_id))
        if narration.lane == Lane.POI:
            if delivery.place is None:
                raise ValueError('POI narration requires its actual place metadata')
            points = self.pois((delivery.place,), identifier)
        else:
            if delivery.location is None:
                raise ValueError('Area narration requires the request location')
            points = self.pois((), identifier)
            points['data'] = [self._point(self._route_point_name(delivery.location),
                                          delivery.location.position, delivery.image_url)]
        return points, dict(type='narration', narration_id=identifier, text=narration.text)

    @staticmethod
    def error(text):
        return dict(type='error', text=text)
