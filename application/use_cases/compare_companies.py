"""Use case: comparison data for the dashboard."""
from __future__ import annotations

from application.dto.comparison_dto import ComparisonDTO
from application.services.comparison_service import ComparisonService
from domain.entities.company import Company
from domain.entities.financial_metric import MetricDefinition
from domain.interfaces.company_repository import CompanyRepository


class CompareCompaniesUseCase:

    def __init__(self, comparison: ComparisonService, companies: CompanyRepository,
                 catalog: dict[str, MetricDefinition]) -> None:
        self._comparison = comparison
        self._companies = companies
        self._catalog = catalog

    def metrics(self) -> list[MetricDefinition]:
        return list(self._catalog.values())

    def companies(self) -> list[Company]:
        return self._companies.list()

    def available_years(self, metric_key: str | None = None) -> list[str]:
        return self._comparison.available_years(metric_key)

    def execute(self, metric_key: str, company_ids: tuple[str, ...], financial_year: str) -> ComparisonDTO:
        return self._comparison.compare(self._catalog[metric_key], company_ids, financial_year)
