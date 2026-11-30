"""Document chunk entity."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentChunk:
    """A retrievable piece of a report page. Never spans two pages, so the
    page reference of every chunk is exact."""

    chunk_id: str
    report_id: str
    company_id: str
    financial_year: str
    pdf_page: int
    printed_page: str | None
    text: str

    @staticmethod
    def make_id(report_id: str, pdf_page: int, index: int) -> str:
        """Build a stable, human-readable chunk identifier."""
        return f"{report_id}:p{pdf_page:04d}:c{index:02d}"


@dataclass(frozen=True)
class ScoredChunk:
    """A chunk returned by retrieval with its relevance score (higher is better)."""

    chunk: DocumentChunk
    score: float
