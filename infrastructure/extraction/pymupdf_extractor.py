"""PyMuPDF implementation of :class:`DocumentExtractor`."""
from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import ExtractionError, InvalidDocumentError
from domain.interfaces.document_extractor import DocumentExtractor

logger = logging.getLogger(__name__)


class PyMuPDFExtractor(DocumentExtractor):
    """Extracts page text (reading order) and, optionally, tables.

    Table detection (``page.find_tables``) is slow on 300-page reports, so it is opt-in
    via ``EXTRACT_TABLES=true``. Table text is already part of the page text either way.
    """

    def __init__(self, extract_tables: bool = False) -> None:
        self._extract_tables = extract_tables

    def validate(self, file_path: str) -> int:
        path = Path(file_path)
        if not path.is_file():
            raise InvalidDocumentError(f"File not found: {path.name}")
        if path.suffix.lower() != ".pdf":
            raise InvalidDocumentError(f"Not a PDF file: {path.name}")
        try:
            with fitz.open(path) as doc:
                if doc.needs_pass:
                    raise InvalidDocumentError(f"PDF is password-protected: {path.name}")
                if doc.page_count == 0:
                    raise InvalidDocumentError(f"PDF has no pages: {path.name}")
                return doc.page_count
        except InvalidDocumentError:
            raise
        except Exception as exc:  # PyMuPDF raises several concrete types
            raise InvalidDocumentError(f"Cannot open PDF {path.name}: {exc}") from exc

    def extract_pages(self, file_path: str, report_id: str) -> list[ReportPage]:
        self.validate(file_path)
        pages: list[ReportPage] = []
        try:
            with fitz.open(file_path) as doc:
                for index, page in enumerate(doc, start=1):
                    pages.append(ReportPage(report_id=report_id, pdf_page=index,
                                            text=self._page_text(page, index),
                                            tables=self._page_tables(page, index)))
        except InvalidDocumentError:
            raise
        except Exception as exc:
            raise ExtractionError(f"Extraction failed for {Path(file_path).name}: {exc}") from exc
        return pages

    @staticmethod
    def _page_text(page: "fitz.Page", index: int) -> str:
        try:
            return page.get_text("text", sort=True) or ""
        except Exception as exc:  # one bad page must not kill the report – but is logged
            logger.warning("Text extraction failed on PDF page %s: %s", index, exc)
            return ""

    def _page_tables(self, page: "fitz.Page", index: int) -> tuple[str, ...]:
        if not self._extract_tables:
            return ()
        try:
            found = page.find_tables()
            return tuple(self._table_to_text(t.extract()) for t in found.tables)
        except Exception as exc:
            logger.warning("Table extraction failed on PDF page %s: %s", index, exc)
            return ()

    @staticmethod
    def _table_to_text(rows: list[list[str | None]]) -> str:
        return "\n".join(" | ".join((cell or "").replace("\n", " ").strip() for cell in row)
                         for row in rows)
