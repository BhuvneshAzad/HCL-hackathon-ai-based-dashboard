"""PyMuPDF implementation of :class:`DocumentExtractor`."""
from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import ExtractionError, InvalidDocumentError
from domain.interfaces.document_extractor import DocumentExtractor

logger = logging.getLogger(__name__)

# Legacy rupee fonts draw the rupee sign on ordinary keys, so its text reads as "H", "J", "`"...
_RUPEE_KEYS = "HJBDE`"
_RUPEE_CMAP = (
    "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
    "/CMapName /RupeeSign def\n/CMapType 2 def\n"
    "1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
    f"{len(_RUPEE_KEYS) + 1} beginbfchar\n<20> <0020>\n"
    + "".join(f"<{ord(key):02X}> <20B9>\n" for key in _RUPEE_KEYS)
    + "endbfchar\nendcmap\nend\nend\n").encode("ascii")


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
                self._map_rupee_fonts(doc)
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
            if page.rotation:
                return PyMuPDFExtractor._rotated_page_text(page)
            return page.get_text("text", sort=True) or ""
        except Exception as exc:  # one bad page must not kill the report – but is logged
            logger.warning("Text extraction failed on PDF page %s: %s", index, exc)
            return ""

    @staticmethod
    def _map_rupee_fonts(doc: "fitz.Document") -> None:
        """Make rupee-font glyphs extract as the rupee sign (in memory; the PDF is unchanged)."""
        try:
            fonts = {font[0] for page in doc for font in page.get_fonts()
                     if "rupee" in font[3].lower() and font[2] in ("TrueType", "Type1")}
            if not fonts:
                return
            cmap = doc.get_new_xref()
            doc.update_object(cmap, "<<>>")
            doc.update_stream(cmap, _RUPEE_CMAP, new=True)
            for font in fonts:
                doc.xref_set_key(font, "ToUnicode", f"{cmap} 0 R")
        except Exception as exc:  # text stays readable without the mapping
            logger.warning("Rupee font mapping failed: %s", exc)

    @staticmethod
    def _rotated_page_text(page: "fitz.Page") -> str:
        """Read a rotated page as displayed; sideways margin text goes last, not into table rows."""
        page.remove_rotation()
        body = fitz.Rect()
        sideways: list[str] = []
        for block in page.get_text("dict", flags=0)["blocks"]:
            for line in block.get("lines", []):
                if abs(line["dir"][0]) > 0.9:
                    body |= fitz.Rect(line["bbox"])
                else:
                    sideways.append("".join(span["text"] for span in line["spans"]))
        if body.is_empty:
            return page.get_text("text", sort=True) or ""
        return "\n".join([page.get_text("text", sort=True, clip=body), *sideways])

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
