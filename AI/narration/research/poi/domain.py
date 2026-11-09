from dataclasses import dataclass
from narration.domain import Place

@dataclass(frozen=True)
class PoiDiscoveryResult:
    candidates: tuple[Place, ...]
    selected_ids: tuple[str, ...] = ()
