"""Validates evidence identifiers and builds citations from trusted metadata only."""
from __future__ import annotations

from dataclasses import dataclass

from domain.entities.citation import Citation
from domain.entities.document_chunk import DocumentChunk
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.report_repository import ReportRepository


@dataclass(frozen=True)
class CitationResult:
    citations: tuple[Citation, ...]
    invalid_ids: tuple[str, ...]


class CitationService:
    """An evidence id is valid only if it was handed to the generator *and* its report and
    page exist in the repository. LLM-supplied text is never used in a citation."""

    def __init__(self, report_repository: ReportRepository, company_repository: CompanyRepository,
                 excerpt_chars: int = 320) -> None:
        self._reports = report_repository
        self._companies = company_repository
        self._excerpt_chars = excerpt_chars

    def build(self, evidence_ids: list[str], evidence: dict[str, DocumentChunk]) -> CitationResult:
        citations: list[Citation] = []
        invalid: list[str] = []
        for evidence_id in dict.fromkeys(str(e).strip() for e in evidence_ids):
            chunk = evidence.get(evidence_id)
            citation = self.from_chunk(chunk) if chunk else None
            if citation is None:
                invalid.append(evidence_id)
            elif citation not in citations:
                citations.append(citation)
        return CitationResult(tuple(citations), tuple(invalid))

    def from_chunk(self, chunk: DocumentChunk) -> Citation | None:
        report = self._reports.get(chunk.report_id)
        if report is None or self._reports.get_page(chunk.report_id, chunk.pdf_page) is None:
            return None
        company = self._companies.get(chunk.company_id)
        excerpt = chunk.text if len(chunk.text) <= self._excerpt_chars else chunk.text[: self._excerpt_chars] + "…"
        return Citation(chunk_id=chunk.chunk_id, report_id=report.report_id,
                        company_id=chunk.company_id,
                        company_name=company.name if company else chunk.company_id,
                        report_title=report.title, financial_year=report.financial_year,
                        pdf_page=chunk.pdf_page, printed_page=chunk.printed_page, excerpt=excerpt)
