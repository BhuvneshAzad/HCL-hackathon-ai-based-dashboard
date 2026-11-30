"""JSON-file implementation of :class:`MetricRepository`."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from domain.entities.financial_metric import (ExtractionMethod, ExtractionStatus, FinancialMetric,
                                              StatementBasis, ValidationStatus)
from domain.interfaces.metric_repository import MetricRepository
from infrastructure.persistence.file_storage import read_json, write_json_atomic


class JSONMetricRepository(MetricRepository):
    """All metrics in a single ``metrics.json`` keyed by ``metric_id``."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)

    def _load(self) -> dict[str, FinancialMetric]:
        raw = read_json(self._path, {})
        return {mid: self._from_dict(d) for mid, d in raw.items()}

    @staticmethod
    def _from_dict(d: dict) -> FinancialMetric:
        return FinancialMetric(**{
            **d,
            "basis": StatementBasis(d["basis"]),
            "extraction_method": ExtractionMethod(d["extraction_method"]),
            "extraction_status": ExtractionStatus(d["extraction_status"]),
            "validation_status": ValidationStatus(d["validation_status"]),
            "validation_notes": tuple(d.get("validation_notes", ())),
        })

    def save_many(self, metrics: list[FinancialMetric]) -> None:
        stored = self._load()
        for metric in metrics:
            stored[metric.metric_id] = metric
        write_json_atomic(self._path, {mid: asdict(m) for mid, m in stored.items()})

    def list(self, *, metric_key: str | None = None, company_ids: tuple[str, ...] = (),
             financial_year: str | None = None) -> list[FinancialMetric]:
        return [m for m in self._load().values()
                if (metric_key is None or m.metric_key == metric_key)
                and (not company_ids or m.company_id in company_ids)
                and (financial_year is None or m.financial_year == financial_year)]

    def delete_for_report(self, report_id: str) -> int:
        stored = self._load()
        kept = {mid: m for mid, m in stored.items() if m.report_id != report_id}
        write_json_atomic(self._path, {mid: asdict(m) for mid, m in kept.items()})
        return len(stored) - len(kept)
