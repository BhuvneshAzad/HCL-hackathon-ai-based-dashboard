"""Report page entity."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ReportPage:
    """Text of a single PDF page.

    Attributes:
        report_id: Owning report.
        pdf_page: 1-based physical page index in the PDF.
        text: Normalised page text.
        printed_page: Page label printed on the page, if it could be identified.
        tables: Optional tables rendered as pipe-delimited text.
    """

    report_id: str
    pdf_page: int
    text: str
    printed_page: str | None = None
    tables: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_empty(self) -> bool:
        """A page with (almost) no machine-readable text."""
        return len(self.text.strip()) < 20
