"""Port: similarity search over document chunks."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from domain.entities.document_chunk import DocumentChunk, ScoredChunk


@dataclass(frozen=True)
class SearchFilter:
    """Metadata filter. Empty tuples mean "no restriction"."""

    company_ids: tuple[str, ...] = field(default_factory=tuple)
    financial_years: tuple[str, ...] = field(default_factory=tuple)
    report_ids: tuple[str, ...] = field(default_factory=tuple)

    def matches(self, chunk: DocumentChunk) -> bool:
        return ((not self.company_ids or chunk.company_id in self.company_ids)
                and (not self.financial_years or chunk.financial_year in self.financial_years)
                and (not self.report_ids or chunk.report_id in self.report_ids))


class VectorStore(ABC):
    """Stores chunk vectors together with their full chunk metadata.

    Contract: ``search`` returns at most ``top_k`` results that all satisfy
    ``search_filter``, ordered by descending score.
    """

    @abstractmethod
    def add(self, chunks: list[DocumentChunk], vectors: list[list[float]]) -> None:
        """Add chunks; ``len(chunks) == len(vectors)``."""

    @abstractmethod
    def search(self, query_vector: list[float], top_k: int,
               search_filter: SearchFilter | None = None) -> list[ScoredChunk]:
        """Return the most similar chunks."""

    @abstractmethod
    def remove_report(self, report_id: str) -> int:
        """Delete all chunks of a report; return how many were removed."""

    @abstractmethod
    def get_chunk(self, chunk_id: str) -> DocumentChunk | None:
        """Look up a stored chunk by id."""

    @abstractmethod
    def count(self) -> int:
        """Number of stored chunks."""

    @abstractmethod
    def save(self) -> None:
        """Persist the index."""
