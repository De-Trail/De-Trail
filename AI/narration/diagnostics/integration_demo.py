"""Explicit synthetic catalog; the rest of the diagnostic flow uses real managers."""
import struct

class DemoCatalog:
    def iter_rows(self, location, *, radius_m):
        for i, category in enumerate(('museum','bridge')):
            yield dict(id=f'demo-{i}', names={'primary':f'Demo POI {i}'},
                geometry=struct.pack('<BIdd',1,1,location.lon,location.lat+i*.0008),
                taxonomy={'primary':category,'hierarchy':[category]})
