"""Port: text → dense vectors."""
from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Produces L2-normalised embeddings so inner product equals cosine similarity."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Identifier stored with the index (e.g. ``sentence-transformers/all-MiniLM-L6-v2``)."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Vector dimensionality."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of passages."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query."""
