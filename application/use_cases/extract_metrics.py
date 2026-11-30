"""Use case: produce validated metric records (curated entries and/or LLM-assisted)."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from application.services.financial_analysis_service import FinancialAnalysisService
from domain.entities.financial_metric import ExtractionMethod, FinancialMetric, MetricDefinition
from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import ITInsightError, ReportNotFoundError
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.metric_repository import MetricRepository
from domain.interfaces.report_repository import ReportRepository

logger = logging.getLogger(__name__)


@dataclass
class ExtractionSummary:
    validated: int = 0
    failed: int = 0
    messages: list[str] = field(default_factory=list)

    def add(self, metrics: list[FinancialMetric]) -> None:
        for m in metrics:
            if m.is_validated:
                self.validated += 1
            else:
                self.failed += 1
                self.messages.append(f"{m.company_id} {m.metric_key} ({m.dimension or 'total'}): "
                                     + "; ".join(m.validation_notes))


class ExtractMetricsUseCase:

    def __init__(self, analysis: FinancialAnalysisService, reports: ReportRepository,
                 companies: CompanyRepository, metrics: MetricRepository,
                 catalog: dict[str, MetricDefinition]) -> None:
        self._analysis = analysis
        self._reports = reports
        self._companies = companies
        self._metrics = metrics
        self._catalog = catalog

    @property
    def catalog(self) -> dict[str, MetricDefinition]:
        return self._catalog

    def load_curated(self, path: str) -> ExtractionSummary:
        """Validate and store every entry of a curated metrics JSON file."""
        summary = ExtractionSummary()
        file = Path(path)
        if not file.exists():
            summary.messages.append(f"No curated metrics file at {file}.")
            return summary
        entries = json.loads(file.read_text(encoding="utf-8"))
        results: list[FinancialMetric] = []
        for entry in entries:
            report = self._reports.get(str(entry.get("report_id", "")))
            definition = self._catalog.get(str(entry.get("metric_key", "")))
            if report is None or definition is None:
                summary.failed += 1
                summary.messages.append(f"Skipped entry {entry.get('report_id')}/{entry.get('metric_key')}: "
                                        "unknown report or metric.")
                continue
            results.append(self._analysis.validate_curated(entry, report, definition))
        self._metrics.save_many(results)
        summary.add(results)
        return summary

    def extract_with_llm(self, report_id: str, metric_keys: list[str] | None = None) -> ExtractionSummary:
        report = self._reports.get(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        company = self._companies.get(report.company_id)
        pages = self._reports.get_pages(report_id)
        summary = ExtractionSummary()
        for key in metric_keys or list(self._catalog):
            definition = self._catalog[key]
            try:
                metrics = self._analysis.extract_with_llm(report, company.name if company else report.company_id,
                                                          pages, definition)
            except ITInsightError as exc:
                summary.messages.append(f"{definition.label}: {exc}")
                continue
            if not metrics:
                summary.messages.append(f"{definition.label}: not found on candidate pages.")
            # Team-checked values win, whatever basis or segment name the LLM used.
            curated_years = {m.financial_year for m in self._metrics.list(metric_key=key,
                                                                          company_ids=(report.company_id,))
                             if m.is_validated and m.extraction_method == ExtractionMethod.CURATED}
            kept = [m for m in metrics if m.financial_year not in curated_years]
            if len(kept) < len(metrics):
                summary.messages.append(f"{definition.label}: kept the curated value(s); "
                                        f"{len(metrics) - len(kept)} extracted value(s) ignored.")
            metrics = kept
            self._metrics.save_many(metrics)
            summary.add(metrics)
        return summary

    def candidate_pages(self, report_id: str, metric_key: str) -> list[ReportPage]:
        """Pages most likely to disclose a metric – helps the team curate values."""
        return self._analysis.candidate_pages(self._reports.get_pages(report_id), self._catalog[metric_key])

    def list_metrics(self) -> list[FinancialMetric]:
        return self._metrics.list()
