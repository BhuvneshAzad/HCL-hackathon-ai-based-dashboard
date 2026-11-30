"""Use case: read-only views of registered reports for the Report Library page."""
from __future__ import annotations

import csv
import io

from domain.entities.annual_report import AnnualReport
from domain.entities.company import Company
from domain.entities.report_page import ReportPage
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.report_repository import ReportRepository

SOURCE_REGISTER_COLUMNS = ("company_name", "nse_symbol", "report_title", "financial_year",
                           "source_url", "download_date", "file_name", "sha256")


class ReportLibraryUseCase:

    def __init__(self, reports: ReportRepository, companies: CompanyRepository) -> None:
        self._reports = reports
        self._companies = companies

    def companies(self) -> list[Company]:
        return self._companies.list()

    def list_reports(self) -> list[AnnualReport]:
        return self._reports.list()

    def page(self, report_id: str, pdf_page: int) -> ReportPage | None:
        return self._reports.get_page(report_id, pdf_page)

    def search_pages(self, report_id: str, phrase: str, limit: int = 20) -> list[ReportPage]:
        phrase = phrase.lower().strip()
        if not phrase:
            return []
        return [p for p in self._reports.get_pages(report_id) if phrase in p.text.lower()][:limit]

    def source_register_csv(self) -> str:
        """Source register generated from the registered reports."""
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(SOURCE_REGISTER_COLUMNS)
        for report in self._reports.list():
            company = self._companies.get(report.company_id)
            writer.writerow([company.name if company else report.company_id,
                             company.nse_symbol if company else "", report.title, report.financial_year,
                             report.source_url, report.download_date,
                             report.file_path.replace("\\", "/").split("/")[-1], report.sha256])
        return buffer.getvalue()
