"""Local embedding generation using Jina Embeddings v2 Base Code."""

import logging
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbedderProtocol(Protocol):
    """Protocol for text-to-vector embedders (enables clean test doubles)."""

    def embed_texts(self, texts: list[str], batch_size: int = 4) -> list[list[float]]:
        """Embed a batch of passages into 768-dimensional vectors."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Embed a single natural-language search query."""
        ...


class JinaCodeEmbedder:
    """Lazy-loading local embedder powered by Jina Embeddings v2 Base Code."""

    def __init__(
        self,
        model_name: str = "jinaai/jina-embeddings-v2-base-code",
        max_seq_length: int = 512,
    ) -> None:
        self.model_name = model_name
        self.max_seq_length = max_seq_length
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info(
                "Loading local embedding model: %s (max_seq_length=%d)",
                self.model_name,
                self.max_seq_length,
            )
            model = SentenceTransformer(self.model_name, trust_remote_code=True)
            model.max_seq_length = self.max_seq_length
            self._model = model
        return self._model

    def embed_texts(self, texts: list[str], batch_size: int = 4) -> list[list[float]]:
        """Generate normalized 768-dim embeddings locally with bounded memory."""
        if not texts:
            return []
        import torch

        model = self._load_model()
        with torch.inference_mode():
            vectors = model.encode(
                texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        return [vec.tolist() for vec in vectors]

    def embed_query(self, query: str) -> list[float]:
        """Generate a normalized 768-dim embedding for a search query."""
        result = self.embed_texts([query], batch_size=1)
        return result[0]


@lru_cache(maxsize=2)
def get_embedder(
    model_name: str | None = None,
    max_seq_length: int | None = None,
) -> JinaCodeEmbedder:
    """Return cached local Jina embedder instance."""
    settings = get_settings()
    resolved_model = model_name or settings.jina_embedding_model
    resolved_seq_len = max_seq_length or settings.embedding_max_seq_length
    return JinaCodeEmbedder(model_name=resolved_model, max_seq_length=resolved_seq_len)
