"""Use case: register and extract an annual-report PDF (and index it)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from application.services.document_processing_service import DocumentProcessingService
from application.use_cases.build_search_index import BuildSearchIndexUseCase
from domain.entities.annual_report import AnnualReport, ReportStatus
from domain.exceptions.domain_exceptions import CompanyNotFoundError, ScannedDocumentError
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.document_extractor import DocumentExtractor
from domain.interfaces.report_repository import ReportRepository
from domain.rules.financial_year import normalize_financial_year

logger = logging.getLogger(__name__)


class ReportFileStore(Protocol):
    def store_file(self, company_id: str, source_path: str) -> str: ...
    def sha256(self, path: str) -> str: ...


@dataclass(frozen=True)
class IngestRequest:
    file_path: str
    company_id: str
    title: str
    financial_year: str
    source_url: str = ""
    download_date: str = ""


@dataclass(frozen=True)
class IngestResult:
    report_id: str
    status: str
    page_count: int
    empty_pages: tuple[int, ...]
    printed_pages_detected: int
    chunks_indexed: int
    message: str


class IngestReportUseCase:

    def __init__(self, extractor: DocumentExtractor, processing: DocumentProcessingService,
                 reports: ReportRepository, companies: CompanyRepository, file_store: ReportFileStore,
                 index_builder: BuildSearchIndexUseCase | None = None,
                 max_empty_page_ratio: float = 0.5) -> None:
        self._extractor = extractor
        self._processing = processing
        self._reports = reports
        self._companies = companies
        self._files = file_store
        self._index_builder = index_builder
        self._max_empty_ratio = max_empty_page_ratio

    def execute(self, request: IngestRequest) -> IngestResult:
        if self._companies.get(request.company_id) is None:
            raise CompanyNotFoundError(f"Unknown company '{request.company_id}'. Add it to companies.json.")
        financial_year = normalize_financial_year(request.financial_year)
        self._extractor.validate(request.file_path)

        stored_path = self._files.store_file(request.company_id, request.file_path)
        report = AnnualReport(
            report_id=f"{request.company_id}_{financial_year}", company_id=request.company_id,
            title=request.title.strip() or f"Annual Report {financial_year}",
            financial_year=financial_year, file_path=stored_path, source_url=request.source_url,
            download_date=request.download_date or date.today().isoformat(),
            sha256=self._files.sha256(stored_path))

        pages = self._processing.prepare_pages(self._extractor.extract_pages(stored_path, report.report_id))
        report.page_count = len(pages)
        report.empty_pages = [p.pdf_page for p in pages if p.is_empty]
        empty_ratio = len(report.empty_pages) / max(1, len(pages))

        if empty_ratio > self._max_empty_ratio:
            report.status = ReportStatus.FAILED
            report.status_message = (f"{len(report.empty_pages)} of {len(pages)} pages have no machine-readable "
                                     "text. The PDF appears to be scanned; OCR is not supported.")
            self._reports.save(report)
            raise ScannedDocumentError(report.status_message)

        report.status = ReportStatus.PARTIAL if report.empty_pages else ReportStatus.EXTRACTED
        report.status_message = (f"{len(report.empty_pages)} page(s) without text (e.g. full-page images)."
                                 if report.empty_pages else "All pages extracted.")
        self._reports.save_pages(report.report_id, pages)
        self._reports.save(report)
        logger.info("Ingested %s: %s pages, %s empty", report.report_id, len(pages), len(report.empty_pages))

        chunks = self._index_builder.execute(report.report_id) if self._index_builder else 0
        return IngestResult(report.report_id, report.status.value, report.page_count,
                            tuple(report.empty_pages), sum(1 for p in pages if p.printed_page),
                            chunks, report.status_message)
