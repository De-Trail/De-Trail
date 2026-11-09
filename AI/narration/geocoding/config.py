from dataclasses import dataclass

@dataclass(frozen=True)
class GeocodingConfig:
    timeout_s: float = 10
    language_tag: str = 'pl'
    cache_size: int = 256
