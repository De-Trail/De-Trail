import struct
def _point_from_wkb(value: bytes | None) -> tuple[float, float] | None:
    if not value or len(value) < 21:
        return None
    order = "<" if value[0] == 1 else ">" if value[0] == 0 else ""
    if not order or struct.unpack(f"{order}I", value[1:5])[0] != 1:
        return None
    lon, lat = struct.unpack(f"{order}dd", value[5:21])
    if not -180 <= lon <= 180 or not -90 <= lat <= 90:
        return None
    return lat, lon

def _common_names(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [name for part in value.values() for name in _common_names(part)]
    if isinstance(value, (list, tuple)):
        return [name for part in value for name in _common_names(part)]
    return []
