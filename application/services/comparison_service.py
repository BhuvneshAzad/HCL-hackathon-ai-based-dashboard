"""Builds like-for-like comparisons from validated metric records."""
from __future__ import annotations

from collections import Counter

from application.dto.comparison_dto import ComparisonDTO, ComparisonRowDTO
from domain.entities.financial_metric import FinancialMetric, MetricDefinition, StatementBasis
from domain.exceptions.domain_exceptions import IncomparableUnitsError, UnknownUnitError
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.metric_repository import MetricRepository
from domain.interfaces.report_repository import ReportRepository
from domain.rules.units import Unit, convert, parse_unit


class ComparisonService:
    """Compares one metric for one financial year across companies.

    Rules:
    * only ``VALIDATED`` metrics are charted; failed ones are listed with their reasons;
    * units are converted only within the same currency;
    * if a company has both consolidated and standalone figures, consolidated is used;
    * any basis/unit/segment mismatch is surfaced as a warning.
    """

    def __init__(self, metric_repository: MetricRepository, report_repository: ReportRepository,
                 company_repository: CompanyRepository) -> None:
        self._metrics = metric_repository
        self._reports = report_repository
        self._companies = company_repository

    def available_years(self, metric_key: str | None = None) -> list[str]:
        years = {m.financial_year for m in self._metrics.list(metric_key=metric_key) if m.is_validated}
        return sorted(years, reverse=True)

    def compare(self, definition: MetricDefinition, company_ids: tuple[str, ...],
                financial_year: str) -> ComparisonDTO:
        records = self._metrics.list(metric_key=definition.key, company_ids=company_ids,
                                     financial_year=financial_year)
        selected = self._select(records)
        warnings: list[str] = []
        target = self._target_unit([m for m in selected if m.is_validated])

        rows = [self._row(m, definition, target) for m in selected]
        rows.sort(key=lambda r: (r.company_name, r.dimension or ""))

        charted = [r for r in rows if r.validated]
        bases = {r.basis for r in charted if r.basis != StatementBasis.NOT_APPLICABLE.value}
        if len(bases) > 1:
            warnings.append("Values mix accounting bases (" + ", ".join(sorted(bases)) +
                            "); they are not strictly comparable.")
        if any(r.validated and not r.comparable for r in rows):
            warnings.append(f"Some values use units that cannot be converted to {target.canonical if target else 'a common unit'}"
                            " and are excluded from the chart.")
        if any(not r.validated for r in rows):
            warnings.append("Some extracted values failed validation and are not charted (see table).")
        if definition.has_dimension and len({r.company_id for r in charted}) > 1:
            warnings.append("Segment definitions are company-specific (e.g. 'Americas' vs 'North America'); "
                            "compare segments with care.")

        present = {r.company_id for r in charted}
        missing = tuple(cid for cid in company_ids if cid not in present)
        for cid in missing:
            company = self._companies.get(cid)
            warnings.append(f"No validated {definition.label.lower()} for "
                            f"{company.name if company else cid} in {financial_year}.")

        return ComparisonDTO(metric_key=definition.key, metric_label=definition.label,
                             financial_year=financial_year,
                             display_unit=target.canonical if target else "",
                             has_dimension=definition.has_dimension, rows=tuple(rows),
                             warnings=tuple(warnings), missing_companies=missing)

    @staticmethod
    def _select(records: list[FinancialMetric]) -> list[FinancialMetric]:
        """Prefer consolidated over other bases per (company, dimension)."""
        priority = {StatementBasis.CONSOLIDATED: 0, StatementBasis.NOT_APPLICABLE: 1,
                    StatementBasis.UNKNOWN: 2, StatementBasis.STANDALONE: 3}
        best: dict[tuple[str, str | None], FinancialMetric] = {}
        for metric in records:
            key = (metric.company_id, metric.dimension)
            current = best.get(key)
            rank = (not metric.is_validated, priority[metric.basis])
            if current is None or rank < (not current.is_validated, priority[current.basis]):
                best[key] = metric
        return list(best.values())

    @staticmethod
    def _target_unit(validated: list[FinancialMetric]) -> Unit | None:
        units = []
        for metric in validated:
            try:
                units.append(parse_unit(metric.unit))
            except UnknownUnitError:
                continue
        if not units:
            return None
        currency = Counter(u.currency for u in units).most_common(1)[0][0]
        same_currency = [u for u in units if u.currency == currency]
        return Counter(same_currency).most_common(1)[0][0]

    def _row(self, metric: FinancialMetric, definition: MetricDefinition,
             target: Unit | None) -> ComparisonRowDTO:
        company = self._companies.get(metric.company_id)
        report = self._reports.get(metric.report_id)
        notes = list(metric.validation_notes)
        display_value: float | None = None
        comparable = False
        if metric.is_validated and target is not None:
            try:
                display_value = convert(metric.value, parse_unit(metric.unit), target)
                comparable = True
                if metric.unit != target.canonical:
                    notes.append(f"Converted from {metric.unit} to {target.canonical}.")
            except (IncomparableUnitsError, UnknownUnitError) as exc:
                notes.append(str(exc))
        return ComparisonRowDTO(
            company_id=metric.company_id, company_name=company.name if company else metric.company_id,
            metric_label=definition.label, dimension=metric.dimension, value=metric.value,
            unit=metric.unit, display_value=display_value,
            display_unit=target.canonical if target else metric.unit,
            financial_year=metric.financial_year, basis=metric.basis.value, report_id=metric.report_id,
            report_title=report.title if report else metric.report_id, pdf_page=metric.pdf_page,
            printed_page=metric.printed_page, source_text=metric.source_text,
            extraction_method=metric.extraction_method.value, validated=metric.is_validated,
            comparable=comparable, notes=tuple(notes))
