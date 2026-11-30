"""Financial metric entities."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StatementBasis(str, Enum):
    """Accounting basis of a disclosed figure."""

    CONSOLIDATED = "consolidated"
    STANDALONE = "standalone"
    NOT_APPLICABLE = "not_applicable"  # e.g. headcount, attrition
    UNKNOWN = "unknown"


class ExtractionMethod(str, Enum):
    """How the value was obtained. Every method is validated identically."""

    LLM_ASSISTED = "llm_assisted"
    CURATED = "curated"  # entered by the team from the PDF, verified on page


class ExtractionStatus(str, Enum):
    EXTRACTED = "extracted"
    NOT_FOUND = "not_found"


class ValidationStatus(str, Enum):
    VALIDATED = "validated"
    FAILED = "failed"


@dataclass(frozen=True)
class MetricDefinition:
    """Describes a metric the platform knows how to compare.

    Attributes:
        key: Machine key, e.g. ``"revenue"``.
        label: Display label.
        unit_kind: ``"currency"``, ``"percent"`` or ``"count"``.
        keywords: Phrases used to locate candidate pages.
        has_dimension: True for breakdowns (geography / vertical).
        description: Guidance for extractors.
    """

    key: str
    label: str
    unit_kind: str
    keywords: tuple[str, ...]
    has_dimension: bool = False
    description: str = ""


@dataclass(frozen=True)
class FinancialMetric:
    """One disclosed figure with full provenance."""

    metric_id: str
    company_id: str
    metric_key: str
    value: float
    unit: str
    financial_year: str
    basis: StatementBasis
    report_id: str
    pdf_page: int
    source_text: str
    printed_page: str | None = None
    dimension: str | None = None
    extraction_method: ExtractionMethod = ExtractionMethod.CURATED
    extraction_status: ExtractionStatus = ExtractionStatus.EXTRACTED
    validation_status: ValidationStatus = ValidationStatus.FAILED
    validation_notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_validated(self) -> bool:
        return self.validation_status == ValidationStatus.VALIDATED

    @staticmethod
    def make_id(company_id: str, metric_key: str, financial_year: str,
                basis: str, dimension: str | None) -> str:
        dim = (dimension or "total").lower().replace(" ", "_")
        return f"{company_id}:{metric_key}:{financial_year}:{basis}:{dim}"
