"""Port: turn a document file into page-level text."""
from __future__ import annotations

from abc import ABC, abstractmethod

from domain.entities.report_page import ReportPage


class DocumentExtractor(ABC):
    """Extracts raw page text from a document. Implementations must:

    * raise :class:`~domain.exceptions.domain_exceptions.InvalidDocumentError` for
      missing / unreadable / encrypted files;
    * return exactly one :class:`ReportPage` per physical page, ``pdf_page`` 1-based,
      including empty pages (so failures stay visible).
    """

    @abstractmethod
    def validate(self, file_path: str) -> int:
        """Check the file is a readable document and return its page count."""

    @abstractmethod
    def extract_pages(self, file_path: str, report_id: str) -> list[ReportPage]:
        """Extract every page. Printed page numbers are detected later by the application."""
