"""Data transfer objects for the comparison dashboard (consumed by the UI only)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ComparisonRowDTO:
    company_id: str
    company_name: str
    metric_label: str
    dimension: str | None
    value: float                 # as disclosed
    unit: str                    # as disclosed (canonical form)
    display_value: float | None  # converted to the comparison unit, None if not comparable
    display_unit: str
    financial_year: str
    basis: str
    report_id: str
    report_title: str
    pdf_page: int
    printed_page: str | None
    source_text: str
    extraction_method: str
    validated: bool
    comparable: bool
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def source_label(self) -> str:
        printed = f", printed p. {self.printed_page}" if self.printed_page else ""
        return f"{self.report_title} – PDF p. {self.pdf_page}{printed}"


@dataclass(frozen=True)
class ComparisonDTO:
    metric_key: str
    metric_label: str
    financial_year: str
    display_unit: str
    has_dimension: bool
    rows: tuple[ComparisonRowDTO, ...]
    warnings: tuple[str, ...]
    missing_companies: tuple[str, ...]

    @property
    def chart_rows(self) -> tuple[ComparisonRowDTO, ...]:
        """Only validated and comparable values may be charted."""
        return tuple(r for r in self.rows if r.validated and r.comparable)
