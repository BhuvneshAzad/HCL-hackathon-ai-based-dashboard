"""Port: persistence of structured financial metrics."""
from __future__ import annotations

from abc import ABC, abstractmethod

from domain.entities.financial_metric import FinancialMetric


class MetricRepository(ABC):

    @abstractmethod
    def save_many(self, metrics: list[FinancialMetric]) -> None:
        """Upsert metrics keyed by ``metric_id``."""

    @abstractmethod
    def list(self, *, metric_key: str | None = None, company_ids: tuple[str, ...] = (),
             financial_year: str | None = None) -> list[FinancialMetric]: ...

    @abstractmethod
    def delete_for_report(self, report_id: str) -> int: ...
