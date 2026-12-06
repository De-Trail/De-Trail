from dataclasses import dataclass

@dataclass(frozen=True)
class ModelsConfig:
    base_url: str = 'https://services.clarin-pl.eu/api/v1/oapi'
    research_model: str = 'gemma-4-31b-it'
    narration_model: str = 'gemma-4-31b-it'
    encoder_model: str = 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
    embedding_dimensions: int = 384
    encoder_batch_size: int = 16
    max_concurrent_calls: int = 4

    def __post_init__(self):
        if self.max_concurrent_calls <= 0:
            raise ValueError("Model concurrency must be positive")

from urllib.parse import urlsplit
@dataclass(frozen=True)
class ClarinConfig:
    base_url: str = "https://services.clarin-pl.eu/api/v1/oapi"
    model_name: str = "gemma-4-31b-it"
    temperature: float = 0.1
    top_p: float = 0.9
    max_tokens: int = 3_000
    request_timeout_seconds: int = 600
    enable_thinking: bool | None = None

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("CLARIN base_url must be an HTTPS URL")
        if not self.model_name.strip() or not 0 <= self.temperature <= 2:
            raise ValueError("Invalid CLARIN model or temperature")
        if not 0 < self.top_p <= 1 or self.max_tokens <= 0 or self.request_timeout_seconds <= 0:
            raise ValueError("Invalid CLARIN generation limits")


@dataclass(frozen=True)
class EmbeddingDedupConfig:
    similarity_threshold: float = 0.8
    batch_size: int = 16
    diagnostic_candidates: int = 5

    def __post_init__(self) -> None:
        if not 0 < self.similarity_threshold < 1:
            raise ValueError("similarity_threshold must be between zero and one")
        if self.batch_size <= 0 or self.diagnostic_candidates <= 0:
            raise ValueError("Embedding batch and candidate limits must be positive")

