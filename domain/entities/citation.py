"""Citation entity."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    """A source reference built exclusively from trusted application metadata."""

    chunk_id: str
    report_id: str
    company_id: str
    company_name: str
    report_title: str
    financial_year: str
    pdf_page: int
    printed_page: str | None
    excerpt: str

    def label(self) -> str:
        """Human-readable reference, e.g. ``TCS – Annual Report (FY2024-25), PDF p. 12 / printed p. 10``."""
        printed = f" / printed p. {self.printed_page}" if self.printed_page else ""
        return (f"{self.company_name} – {self.report_title} ({self.financial_year}), "
                f"PDF p. {self.pdf_page}{printed}")
