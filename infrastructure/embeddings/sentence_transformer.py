"""Embedding providers.

* :class:`SentenceTransformerProvider` – default semantic embedder.
* :class:`HashingEmbeddingProvider` – dependency-free lexical embedder (hashed unigrams +
  bigrams). Used for tests and as a *visible* fallback when the transformer model cannot
  be loaded (e.g. no internet on first run). It is effectively keyword retrieval.
"""
from __future__ import annotations

import hashlib
import math
import re

from domain.exceptions.domain_exceptions import EmbeddingError
from domain.interfaces.embedding_provider import EmbeddingProvider


class SentenceTransformerProvider(EmbeddingProvider):
    """Wraps ``sentence_transformers.SentenceTransformer`` (imported lazily)."""

    def __init__(self, model_name: str, batch_size: int = 32) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError("sentence-transformers is not installed.") from exc
        try:
            self._model = SentenceTransformer(model_name)
        except Exception as exc:
            raise EmbeddingError(f"Could not load embedding model '{model_name}': {exc}") from exc
        self._model_name = model_name
        self._batch_size = batch_size
        self._dimension = int(self._model.get_sentence_embedding_dimension())

    @property
    def name(self) -> str:
        return f"sentence-transformers:{self._model_name}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            vectors = self._model.encode(texts, batch_size=self._batch_size,
                                         normalize_embeddings=True, show_progress_bar=False)
        except Exception as exc:
            raise EmbeddingError(f"Embedding failed: {exc}") from exc
        return [v.tolist() for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_STOP = frozenset("""a an and are as at be by for from has have in is it its of on or that the
this to was were what which who will with how did does do their our your""".split())


class HashingEmbeddingProvider(EmbeddingProvider):
    """Deterministic signed feature-hashing of unigrams and bigrams (L2-normalised)."""

    def __init__(self, dimension: int = 1024) -> None:
        self._dimension = dimension

    @property
    def name(self) -> str:
        return f"hashing:{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _features(self, text: str) -> list[str]:
        tokens = [t for t in _TOKEN.findall(text.lower().replace(",", "")) if t not in _STOP]
        return tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]

    def _embed(self, text: str) -> list[float]:
        counts: dict[int, float] = {}
        for feature in self._features(text):
            digest = hashlib.md5(feature.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "little") % self._dimension
            sign = 1.0 if digest[4] & 1 else -1.0
            counts[bucket] = counts.get(bucket, 0.0) + sign
        vector = [0.0] * self._dimension
        for bucket, value in counts.items():
            vector[bucket] = math.copysign(1.0 + math.log(abs(value)), value) if value else 0.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
