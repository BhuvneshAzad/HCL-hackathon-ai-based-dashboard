"""Domain exception hierarchy. Infrastructure errors are wrapped in these so the
application layer never needs to know about third-party exception types."""
from __future__ import annotations


class ITInsightError(Exception):
    """Base class for all application errors."""


class InvalidDocumentError(ITInsightError):
    """The uploaded file is missing, not a PDF, encrypted or unreadable."""


class ScannedDocumentError(InvalidDocumentError):
    """The PDF has (mostly) no machine-readable text; OCR is not supported."""


class ExtractionError(ITInsightError):
    """Text extraction failed."""


class ReportNotFoundError(ITInsightError):
    """A referenced report does not exist."""


class CompanyNotFoundError(ITInsightError):
    """A referenced company is not registered."""


class AmbiguousFinancialYearError(ITInsightError):
    """A financial year string could not be interpreted unambiguously."""


class UnknownUnitError(ITInsightError):
    """A unit string could not be parsed."""


class IncomparableUnitsError(ITInsightError):
    """Two values cannot be compared without an invalid conversion."""


class EmbeddingError(ITInsightError):
    """The embedding provider failed."""


class VectorStoreError(ITInsightError):
    """The vector store failed or is inconsistent (e.g. embedder mismatch)."""


class LLMProviderError(ITInsightError):
    """The LLM provider failed or is not configured."""
