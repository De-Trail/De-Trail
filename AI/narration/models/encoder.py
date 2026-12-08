"""Conservative, reversible fact matching based only on sentence embeddings."""

from __future__ import annotations

import math
import time
from typing import Protocol


from narration.models.config import ModelsConfig


class FactEncoder(Protocol):
    model_name: str
    dimensions: int

    def encode_many(self, texts: list[str], *, batch_size: int) -> list[list[float]]: ...


class SentenceTransformerFactEncoder:
    """Loads the local model on first use and keeps it in memory for later facts."""

    def __init__(self, model_name: str = ModelsConfig().encoder_model,
                 dimensions: int = ModelsConfig().embedding_dimensions):
        self.model_name = model_name
        self.dimensions = dimensions
        self.loaded_seconds: float | None = None
        self._model = None

    def encode_many(self, texts: list[str], *, batch_size: int) -> list[list[float]]:
        if not texts:
            return []
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError(
                    "Install sentence-transformers and its PyTorch dependency in the "
                    "notebook environment before running embedding diagnostics"
                ) from exc
            started = time.perf_counter()
            self._model = SentenceTransformer(self.model_name, device="cpu")
            self.loaded_seconds = time.perf_counter() - started
            dimensions = self._model.get_sentence_embedding_dimension()
            if not dimensions:
                raise ValueError("Encoder did not report an embedding dimension")
            if dimensions != self.dimensions:
                self._model = None
                raise ValueError('Encoder dimensions do not match model configuration')
        vectors = self._model.encode(
            texts, batch_size=batch_size, show_progress_bar=False,
            convert_to_numpy=True, normalize_embeddings=True,
        )
        return [vector.tolist() for vector in vectors]


def normalized_vector(values: list[float], dimensions: int) -> list[float]:
    if len(values) != dimensions or not all(math.isfinite(value) for value in values):
        raise ValueError("Encoder returned an invalid embedding")
    norm = math.sqrt(sum(value * value for value in values))
    if norm == 0:
        raise ValueError("Encoder returned a zero embedding")
    return [value / norm for value in values]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Cannot compare embeddings with different dimensions")
    return sum(a * b for a, b in zip(left, right))
