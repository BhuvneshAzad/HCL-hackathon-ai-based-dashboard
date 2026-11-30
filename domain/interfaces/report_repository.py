"""Port: persistence of report metadata and extracted pages."""
from __future__ import annotations

from abc import ABC, abstractmethod

from domain.entities.annual_report import AnnualReport
from domain.entities.report_page import ReportPage


class ReportRepository(ABC):

    @abstractmethod
    def save(self, report: AnnualReport) -> None:
        """Insert or update report metadata."""

    @abstractmethod
    def get(self, report_id: str) -> AnnualReport | None: ...

    @abstractmethod
    def list(self) -> list[AnnualReport]: ...

    @abstractmethod
    def delete(self, report_id: str) -> None: ...

    @abstractmethod
    def save_pages(self, report_id: str, pages: list[ReportPage]) -> None:
        """Replace the stored pages of a report."""

    @abstractmethod
    def get_pages(self, report_id: str) -> list[ReportPage]: ...

    def get_page(self, report_id: str, pdf_page: int) -> ReportPage | None:
        """Convenience lookup; implementations may override for efficiency."""
        for page in self.get_pages(report_id):
            if page.pdf_page == pdf_page:
                return page
        return None
