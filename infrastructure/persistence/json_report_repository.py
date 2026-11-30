"""JSON-file implementations of the report and company repositories."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from domain.entities.annual_report import AnnualReport, ReportStatus
from domain.entities.company import Company
from domain.entities.report_page import ReportPage
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.report_repository import ReportRepository
from infrastructure.persistence.file_storage import read_json, write_json_atomic


class JSONReportRepository(ReportRepository):
    """Report metadata in ``<metadata_dir>/reports.json``; pages in ``<pages_dir>/<report_id>.json``."""

    def __init__(self, metadata_dir: str, pages_dir: str) -> None:
        self._reports_path = Path(metadata_dir) / "reports.json"
        self._pages_dir = Path(pages_dir)
        self._page_cache: dict[str, list[ReportPage]] = {}

    def _load_all(self) -> dict[str, AnnualReport]:
        raw = read_json(self._reports_path, {})
        return {rid: AnnualReport(**{**data, "status": ReportStatus(data["status"])})
                for rid, data in raw.items()}

    def _store_all(self, reports: dict[str, AnnualReport]) -> None:
        write_json_atomic(self._reports_path, {rid: asdict(r) for rid, r in reports.items()})

    def save(self, report: AnnualReport) -> None:
        reports = self._load_all()
        reports[report.report_id] = report
        self._store_all(reports)

    def get(self, report_id: str) -> AnnualReport | None:
        return self._load_all().get(report_id)

    def list(self) -> list[AnnualReport]:
        return sorted(self._load_all().values(), key=lambda r: (r.company_id, r.financial_year))

    def delete(self, report_id: str) -> None:
        reports = self._load_all()
        reports.pop(report_id, None)
        self._store_all(reports)
        (self._pages_dir / f"{report_id}.json").unlink(missing_ok=True)
        self._page_cache.pop(report_id, None)

    def save_pages(self, report_id: str, pages: list[ReportPage]) -> None:
        write_json_atomic(self._pages_dir / f"{report_id}.json", [asdict(p) for p in pages])
        self._page_cache[report_id] = list(pages)

    def get_pages(self, report_id: str) -> list[ReportPage]:
        if report_id not in self._page_cache:
            raw = read_json(self._pages_dir / f"{report_id}.json", [])
            self._page_cache[report_id] = [ReportPage(**{**p, "tables": tuple(p.get("tables", ()))})
                                           for p in raw]
        return self._page_cache[report_id]

    def get_page(self, report_id: str, pdf_page: int) -> ReportPage | None:
        pages = self.get_pages(report_id)
        if 1 <= pdf_page <= len(pages) and pages[pdf_page - 1].pdf_page == pdf_page:
            return pages[pdf_page - 1]
        return super().get_page(report_id, pdf_page)


class JSONCompanyRepository(CompanyRepository):
    """Companies in ``companies.json``. Add a company by editing that file."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)

    def _load(self) -> dict[str, Company]:
        raw = read_json(self._path, [])
        return {c["company_id"]: Company(**{**c, "aliases": tuple(c.get("aliases", ()))}) for c in raw}

    def list(self) -> list[Company]:
        return list(self._load().values())

    def get(self, company_id: str) -> Company | None:
        return self._load().get(company_id)

    def save(self, company: Company) -> None:
        companies = self._load()
        companies[company.company_id] = company
        write_json_atomic(self._path, [asdict(c) for c in companies.values()])
