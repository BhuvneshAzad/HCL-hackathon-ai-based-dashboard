"""Annual report entity."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ReportStatus(str, Enum):
    """Lifecycle status of a report's text extraction."""

    REGISTERED = "registered"
    EXTRACTED = "extracted"
    PARTIAL = "partial"  # some pages empty, but report usable
    FAILED = "failed"


@dataclass
class AnnualReport:
    """Metadata for one annual-report PDF.

    ``financial_year`` is always normalised (see ``domain.rules.financial_year``).
    """

    report_id: str
    company_id: str
    title: str
    financial_year: str
    file_path: str
    source_url: str = ""
    download_date: str = ""
    page_count: int = 0
    status: ReportStatus = ReportStatus.REGISTERED
    empty_pages: list[int] = field(default_factory=list)
    indexed: bool = False
    sha256: str = ""
    status_message: str = ""

    @property
    def is_usable(self) -> bool:
        """True when extracted text can be used for analysis."""
        return self.status in (ReportStatus.EXTRACTED, ReportStatus.PARTIAL)
