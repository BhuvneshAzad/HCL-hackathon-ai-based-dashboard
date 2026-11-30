"""Financial metric extraction and deterministic validation.

Metric values can come from two sources – LLM-assisted extraction or team-curated
entries – and **both** pass through :class:`MetricValidator`, which only accepts a value
whose verbatim ``source_text`` is printed on the cited page and contains the value.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Protocol

from domain.entities.annual_report import AnnualReport
from domain.entities.financial_metric import (ExtractionMethod, FinancialMetric, MetricDefinition,
                                              StatementBasis, ValidationStatus)
from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import (AmbiguousFinancialYearError, LLMProviderError,
                                                 UnknownUnitError)
from domain.interfaces.llm_provider import LLMProvider
from domain.interfaces.report_repository import ReportRepository
from domain.rules.financial_year import normalize_financial_year
from domain.rules.units import parse_unit

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MetricCandidate:
    """An unvalidated value as proposed by an extractor or a curator."""

    report_id: str
    metric_key: str
    value_text: str
    unit: str
    financial_year: str
    basis: str
    pdf_page: int
    source_text: str
    dimension: str | None
    method: ExtractionMethod


def parse_number(text: str) -> float:
    """Parse a printed number such as ``2,40,893``, ``24.6``, ``(1,234)``."""
    cleaned = str(text).strip().replace(",", "").replace("₹", "").replace("$", "").replace("%", "").strip()
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()").strip()
    if not re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
        raise ValueError(f"Not a number: '{text}'")
    value = float(cleaned)
    return -value if negative else value


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _digits_present(value_text: str, source_text: str) -> bool:
    """True if the printed number appears in the source text (comma-insensitive)."""
    target = str(value_text).replace(",", "").strip().strip("()").lstrip("₹$").rstrip("%").strip()
    haystack = source_text.replace(",", "")
    return re.search(rf"(?<![\d.]){re.escape(target)}(?![\d])", haystack) is not None


class MetricValidator:
    """Deterministic, explainable validation of a :class:`MetricCandidate`."""

    def __init__(self, report_repository: ReportRepository) -> None:
        self._reports = report_repository

    def validate(self, candidate: MetricCandidate, report: AnnualReport,
                 definition: MetricDefinition) -> FinancialMetric:
        errors: list[str] = []
        notes: list[str] = []

        page = self._reports.get_page(report.report_id, candidate.pdf_page)
        if page is None:
            errors.append(f"PDF page {candidate.pdf_page} does not exist in {report.report_id}.")
        elif not candidate.source_text.strip() or _squash(candidate.source_text) not in _squash(page.text):
            errors.append("Source text was not found verbatim on the cited page.")

        try:
            value = parse_number(candidate.value_text)
        except ValueError as exc:
            errors.append(str(exc))
            value = float("nan")
        if candidate.source_text and not _digits_present(candidate.value_text, candidate.source_text):
            errors.append("Value does not appear inside the source text.")

        unit = candidate.unit
        try:
            parsed = parse_unit(candidate.unit)
            unit = parsed.canonical
            if parsed.kind != definition.unit_kind:
                errors.append(f"Unit kind '{parsed.kind}' does not match expected '{definition.unit_kind}'.")
        except UnknownUnitError as exc:
            errors.append(str(exc))

        financial_year = candidate.financial_year
        try:
            financial_year = normalize_financial_year(candidate.financial_year)
            if financial_year != report.financial_year:
                notes.append(f"Comparative figure for {financial_year} taken from the "
                             f"{report.financial_year} report.")
        except AmbiguousFinancialYearError as exc:
            errors.append(str(exc))

        try:
            basis = StatementBasis(candidate.basis.lower())
        except ValueError:
            basis = StatementBasis.UNKNOWN
        if basis == StatementBasis.UNKNOWN and definition.unit_kind == "currency":
            notes.append("Consolidated/standalone basis not identified.")

        status = ValidationStatus.FAILED if errors else ValidationStatus.VALIDATED
        metric_id = FinancialMetric.make_id(report.company_id, definition.key, financial_year,
                                            basis.value, candidate.dimension)
        if errors:  # a rejected candidate must never overwrite a validated record
            digest = hashlib.sha1(f"{candidate.value_text}|{candidate.pdf_page}|{candidate.source_text}"
                                  .encode("utf-8")).hexdigest()[:8]
            metric_id = f"{metric_id}:rejected-{digest}"
        return FinancialMetric(
            metric_id=metric_id,
            company_id=report.company_id, metric_key=definition.key, value=value, unit=unit,
            financial_year=financial_year, basis=basis, report_id=report.report_id,
            pdf_page=candidate.pdf_page, printed_page=page.printed_page if page else None,
            source_text=candidate.source_text.strip(), dimension=candidate.dimension,
            extraction_method=candidate.method, validation_status=status,
            validation_notes=tuple(errors + notes))


class CandidatePageFinder:
    """Ranks pages by keyword hits so only a few relevant pages are sent to the LLM."""

    def find(self, pages: list[ReportPage], definition: MetricDefinition,
             max_pages: int = 6) -> list[ReportPage]:
        scored = []
        for page in pages:
            lower = page.text.lower()
            hits = sum(lower.count(k.lower()) for k in definition.keywords)
            if hits and re.search(r"\d", lower):
                scored.append((hits, page))
        scored.sort(key=lambda item: (-item[0], item[1].pdf_page))
        return [page for _, page in scored[:max_pages]]


class MetricPromptBuilder(Protocol):
    system_instruction: str

    def build(self, *, metric_label: str, metric_description: str, unit_kind: str,
              has_dimension: bool, company_name: str, financial_year: str,
              pages: list[tuple[int, str]]) -> str: ...


class FinancialAnalysisService:
    """Turns report pages into validated :class:`FinancialMetric` records."""

    def __init__(self, validator: MetricValidator, page_finder: CandidatePageFinder,
                 llm: LLMProvider | None, prompt_builder: MetricPromptBuilder | None,
                 max_candidate_pages: int = 6) -> None:
        self._validator = validator
        self._finder = page_finder
        self._llm = llm
        self._prompts = prompt_builder
        self._max_pages = max_candidate_pages

    def candidate_pages(self, pages: list[ReportPage], definition: MetricDefinition) -> list[ReportPage]:
        return self._finder.find(pages, definition, self._max_pages)

    def extract_with_llm(self, report: AnnualReport, company_name: str, pages: list[ReportPage],
                         definition: MetricDefinition) -> list[FinancialMetric]:
        """Ask the LLM for the metric on candidate pages, then validate every proposal."""
        if self._llm is None or self._prompts is None or not self._llm.is_available():
            raise LLMProviderError("LLM-assisted extraction requires a configured LLM provider.")
        candidates_pages = self.candidate_pages(pages, definition)
        if not candidates_pages:
            return []
        prompt = self._prompts.build(
            metric_label=definition.label, metric_description=definition.description,
            unit_kind=definition.unit_kind, has_dimension=definition.has_dimension,
            company_name=company_name, financial_year=report.financial_year,
            pages=[(p.pdf_page, p.text) for p in candidates_pages])
        raw = self._llm.generate(prompt, system_instruction=self._prompts.system_instruction,
                                 json_output=True)
        return [self._validator.validate(c, report, definition)
                for c in self._parse_llm_items(raw, report.report_id, definition.key)]

    def validate_curated(self, entry: dict, report: AnnualReport,
                         definition: MetricDefinition) -> FinancialMetric:
        """Validate one team-curated entry (see ``data/financial_data/curated_metrics.example.json``)."""
        candidate = MetricCandidate(
            report_id=report.report_id, metric_key=definition.key,
            value_text=str(entry.get("value", "")), unit=str(entry.get("unit", "")),
            financial_year=str(entry.get("financial_year", report.financial_year)),
            basis=str(entry.get("basis", "unknown")), pdf_page=int(entry.get("pdf_page", 0)),
            source_text=str(entry.get("source_text", "")), dimension=entry.get("dimension"),
            method=ExtractionMethod.CURATED)
        return self._validator.validate(candidate, report, definition)

    @staticmethod
    def _parse_llm_items(raw: str, report_id: str, metric_key: str) -> list[MetricCandidate]:
        text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
        try:
            items = json.loads(text).get("metrics", [])
        except (json.JSONDecodeError, AttributeError) as exc:
            raise LLMProviderError(f"LLM returned malformed JSON for metric extraction: {exc}") from exc
        candidates = []
        for item in items if isinstance(items, list) else []:
            try:
                candidates.append(MetricCandidate(
                    report_id=report_id, metric_key=metric_key, value_text=str(item["value"]),
                    unit=str(item.get("unit", "")), financial_year=str(item.get("financial_year", "")),
                    basis=str(item.get("basis", "unknown")), pdf_page=int(item.get("pdf_page", 0)),
                    source_text=str(item.get("source_text", "")), dimension=item.get("dimension"),
                    method=ExtractionMethod.LLM_ASSISTED))
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("Skipping malformed LLM metric item: %s", exc)
        return candidates
