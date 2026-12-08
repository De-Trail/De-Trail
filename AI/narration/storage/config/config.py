"""Independent persistence settings; the backend choice never imports data."""
from dataclasses import dataclass, field
import math
from narration.models.config import ModelsConfig, EmbeddingDedupConfig


@dataclass(frozen=True)
class JsonStorageConfig:
    path: str = 'narration/diagnostics/output/knowledge.json'


@dataclass(frozen=True)
class PostgresStorageConfig:
    pool_size: int = 4
    connect_timeout_s: float = 15
    statement_timeout_s: float = 15
    lock_timeout_s: float = 10
    embedding_dimensions: int = ModelsConfig().embedding_dimensions
    migration_lock_id: int = 612039240
    schema_revision: str = '0003'

    def __post_init__(self):
        if self.pool_size <= 0 or self.embedding_dimensions <= 0:
            raise ValueError('Invalid PostgreSQL limits')
        if not all(math.isfinite(v) and v > 0 for v in
                   (self.connect_timeout_s,self.statement_timeout_s,self.lock_timeout_s)):
            raise ValueError('Database timeouts must be positive and finite')


@dataclass(frozen=True)
class StorageConfig:
    backend: str = 'postgres'
    json: JsonStorageConfig = field(default_factory=JsonStorageConfig)
    postgres: PostgresStorageConfig = field(default_factory=PostgresStorageConfig)
    similarity_threshold: float = EmbeddingDedupConfig().similarity_threshold

    def __post_init__(self):
        if self.backend not in {'json','postgres'}:
            raise ValueError('Unknown storage backend')
        if not 0 < self.similarity_threshold < 1:
            raise ValueError('Invalid deduplication threshold')
