"""Use case: chunk, embed and index a report's pages."""
from __future__ import annotations

import logging

from application.services.document_processing_service import DocumentProcessingService
from domain.exceptions.domain_exceptions import ReportNotFoundError
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.embedding_provider import EmbeddingProvider
from domain.interfaces.report_repository import ReportRepository
from domain.interfaces.vector_store import VectorStore

logger = logging.getLogger(__name__)


class BuildSearchIndexUseCase:

    def __init__(self, processing: DocumentProcessingService, embedder: EmbeddingProvider,
                 vector_store: VectorStore, reports: ReportRepository, companies: CompanyRepository,
                 batch_size: int = 64) -> None:
        self._processing = processing
        self._embedder = embedder
        self._store = vector_store
        self._reports = reports
        self._companies = companies
        self._batch = batch_size

    def execute(self, report_id: str) -> int:
        """(Re)index one report and return the number of chunks stored."""
        report = self._reports.get(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        if not report.is_usable:
            raise ReportNotFoundError(f"{report_id} has no usable extracted text ({report.status.value}).")
        company = self._companies.get(report.company_id)
        company_name = company.name if company else report.company_id

        chunks = self._processing.chunk(report, self._reports.get_pages(report_id))
        vectors: list[list[float]] = []
        for start in range(0, len(chunks), self._batch):
            batch = chunks[start:start + self._batch]
            # Context header improves retrieval; the stored chunk text stays verbatim.
            vectors.extend(self._embedder.embed_documents(
                [f"{company_name} | {report.financial_year} | {c.text}" for c in batch]))

        self._store.remove_report(report_id)
        self._store.add(chunks, vectors)
        self._store.save()
        report.indexed = True
        self._reports.save(report)
        logger.info("Indexed %s chunks for %s", len(chunks), report_id)
        return len(chunks)

    def rebuild_all(self) -> dict[str, int]:
        return {r.report_id: self.execute(r.report_id) for r in self._reports.list() if r.is_usable}
