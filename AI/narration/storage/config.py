from dataclasses import dataclass

@dataclass(frozen=True)
class StorageConfig:
    backend: str = 'postgres'
    json_path: str = 'narration/diagnostics/output/knowledge.json'
    pool_size: int = 4
    connect_timeout_s: float = 15
    statement_timeout_s: float = 15
    lock_timeout_s: float = 10
    similarity_threshold: float = 0.8
    embedding_dimensions: int = 384

    def __post_init__(self):
        if self.backend not in {'json', 'postgres'}:
            raise ValueError('Unknown storage backend')
        if not 0 < self.similarity_threshold < 1:
            raise ValueError('Invalid deduplication threshold')
        if min(self.pool_size, self.embedding_dimensions) <= 0:
            raise ValueError('Invalid storage limits')
