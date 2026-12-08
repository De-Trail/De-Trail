"""General configuration composed from stage-specific immutable settings."""
from dataclasses import dataclass, field
from narration.geocoding.config import GeocodingConfig
from narration.research.config import ResearchConfig
from narration.storage.config import StorageConfig
from narration.retrieval.config import RetrievalConfig
from narration.generation.config import GenerationConfig
from narration.queueing.config import QueueConfig
from narration.models.config import ModelsConfig
from narration.discovery.config import DiscoveryConfig
from narration.welcome.config import WelcomeConfig

@dataclass(frozen=True)
class NarrationConfig:
    history_size: int = 5
    diagnostic_events: int = 1000
    research_enabled: bool = True
    closed_session_cache: int = 20
    welcome: WelcomeConfig = field(default_factory=WelcomeConfig)
    geocoding: GeocodingConfig = field(default_factory=GeocodingConfig)
    research: ResearchConfig = field(default_factory=ResearchConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    generation: GenerationConfig = field(default_factory=GenerationConfig)
    queueing: QueueConfig = field(default_factory=QueueConfig)
    models: ModelsConfig = field(default_factory=ModelsConfig)
    discovery: DiscoveryConfig = field(default_factory=DiscoveryConfig)

    def __post_init__(self):
        if min(self.history_size,self.diagnostic_events,self.closed_session_cache)<=0:
            raise ValueError('Session history and diagnostic limits must be positive')
