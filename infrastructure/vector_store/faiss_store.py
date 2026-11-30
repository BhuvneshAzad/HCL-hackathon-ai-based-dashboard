"""FAISS implementation of :class:`VectorStore` (exact inner-product search)."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

import faiss
import numpy as np

from domain.entities.document_chunk import DocumentChunk, ScoredChunk
from domain.exceptions.domain_exceptions import VectorStoreError
from domain.interfaces.vector_store import SearchFilter, VectorStore

logger = logging.getLogger(__name__)


class FAISSVectorStore(VectorStore):
    """``IndexFlatIP`` + JSON sidecar holding chunk metadata in index order.

    Annual-report corpora are a few thousand chunks, so exact search over the whole
    index is fast and filtering after search is always complete (no missed matches).

    The sidecar records the embedder name. If it differs from the current embedder the
    stored index is *not* loaded (vectors would be meaningless); ``load_warning``
    explains why and the files are left untouched until the next ``save``.
    """

    def __init__(self, index_dir: str, embedder_name: str, dimension: int,
                 index_name: str = "annual_reports") -> None:
        self._dir = Path(index_dir)
        self._index_path = self._dir / f"{index_name}.faiss"
        self._meta_path = self._dir / f"{index_name}.json"
        self._embedder_name = embedder_name
        self._dimension = dimension
        self._index = faiss.IndexFlatIP(dimension)
        self._chunks: list[DocumentChunk] = []
        self._positions: dict[str, int] = {}
        self.load_warning: str | None = None
        self._load()

    # ------------------------------------------------------------------ persistence
    def _load(self) -> None:
        if not (self._index_path.exists() and self._meta_path.exists()):
            return
        try:
            meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VectorStoreError(f"Index metadata unreadable: {exc}") from exc
        if meta.get("embedder") != self._embedder_name or meta.get("dimension") != self._dimension:
            self.load_warning = (f"Saved index was built with '{meta.get('embedder')}' but the current "
                                 f"embedder is '{self._embedder_name}'. Rebuild the index.")
            logger.warning(self.load_warning)
            return
        index = faiss.read_index(str(self._index_path))
        chunks = [DocumentChunk(**c) for c in meta.get("chunks", [])]
        if index.ntotal != len(chunks):
            raise VectorStoreError("Index and metadata are out of sync. Rebuild the index.")
        self._index, self._chunks = index, chunks
        self._positions = {c.chunk_id: i for i, c in enumerate(chunks)}

    def save(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(self._index_path))
        payload = {"embedder": self._embedder_name, "dimension": self._dimension,
                   "chunks": [asdict(c) for c in self._chunks]}
        tmp = self._meta_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._meta_path)
        self.load_warning = None

    # ------------------------------------------------------------------ operations
    def add(self, chunks: list[DocumentChunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise VectorStoreError("chunks and vectors must have the same length.")
        if not chunks:
            return
        duplicates = [c.chunk_id for c in chunks if c.chunk_id in self._positions]
        if duplicates:
            raise VectorStoreError(f"Duplicate chunk ids, remove the report first: {duplicates[:3]}")
        matrix = np.asarray(vectors, dtype="float32")
        if matrix.ndim != 2 or matrix.shape[1] != self._dimension:
            raise VectorStoreError(f"Expected vectors of dimension {self._dimension}.")
        self._index.add(matrix)
        for chunk in chunks:
            self._positions[chunk.chunk_id] = len(self._chunks)
            self._chunks.append(chunk)

    def search(self, query_vector: list[float], top_k: int,
               search_filter: SearchFilter | None = None) -> list[ScoredChunk]:
        if self._index.ntotal == 0 or top_k <= 0:
            return []
        query = np.asarray([query_vector], dtype="float32")
        k = self._index.ntotal if search_filter else min(top_k, self._index.ntotal)
        scores, ids = self._index.search(query, k)
        results: list[ScoredChunk] = []
        for score, idx in zip(scores[0], ids[0]):
            if idx < 0:
                continue
            chunk = self._chunks[idx]
            if search_filter and not search_filter.matches(chunk):
                continue
            results.append(ScoredChunk(chunk=chunk, score=float(score)))
            if len(results) >= top_k:
                break
        return results

    def remove_report(self, report_id: str) -> int:
        keep = [i for i, c in enumerate(self._chunks) if c.report_id != report_id]
        removed = len(self._chunks) - len(keep)
        if removed == 0:
            return 0
        vectors = self._index.reconstruct_n(0, self._index.ntotal) if self._index.ntotal else None
        new_index = faiss.IndexFlatIP(self._dimension)
        if keep and vectors is not None:
            new_index.add(vectors[keep])
        self._index = new_index
        self._chunks = [self._chunks[i] for i in keep]
        self._positions = {c.chunk_id: i for i, c in enumerate(self._chunks)}
        return removed

    def get_chunk(self, chunk_id: str) -> DocumentChunk | None:
        pos = self._positions.get(chunk_id)
        return self._chunks[pos] if pos is not None else None

    def count(self) -> int:
        return len(self._chunks)
