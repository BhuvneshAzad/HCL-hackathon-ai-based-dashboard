"""Finds team-checked metrics that answer a question, as evidence for the answer generators.

Table text loses its column headings, so a generator cannot tell 2026 from 2025 or
consolidated from standalone. Curated metrics already record that. Only *curated* records
are used: an LLM-extracted value can pass validation and still be the wrong figure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from application.services.evidence_validation_service import EvidenceValidationService
from application.services.financial_analysis_service import parse_number
from application.services.retrieval_service import RetrievalResult
from domain.entities.document_chunk import DocumentChunk
from domain.entities.financial_metric import (ExtractionMethod, FinancialMetric, MetricDefinition,
                                              StatementBasis)
from domain.entities.question import Question
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.metric_repository import MetricRepository

_BREAKDOWN = (
    ("geographic_revenue_share", re.compile(r"\bgeograph\w*|\bregions?\b|\bregional\b", re.I)),
    ("vertical_revenue_share", re.compile(r"\bverticals?\b|\b(?:business|industry) segments?\b", re.I)),
)
_TOTALS = (
    ("revenue", re.compile(r"\brevenues?\b(?!\s+(?:growth|per|share|mix|from(?!\s+operations)))", re.I)),
    ("net_profit", re.compile(r"\bnet (?:profit|income)\b(?!\s+margin)|\bprofit (?:after tax|for the year)\b|\bPAT\b", re.I)),
    ("operating_margin", re.compile(r"\b(?:operating(?: profit)?|ebit) margins?\b", re.I)),
    ("employee_headcount", re.compile(r"\bheadcount\b|\b(?:how many|total|number of) (?:\w+ )?employees\b", re.I)),
    ("attrition", re.compile(r"\battrition\b", re.I)),
)
_PRINTED = re.compile(r"\(?\d[\d,]*(?:\.\d+)?\)?")


@dataclass(frozen=True)
class VerifiedEvidence:
    """``chunk.text`` is the verbatim report quote; ``facts`` say what the figures mean."""

    chunk: DocumentChunk
    facts: tuple[str, ...]


class VerifiedMetricService:

    def __init__(self, metrics: MetricRepository, companies: CompanyRepository,
                 catalog: dict[str, MetricDefinition]) -> None:
        self._metrics = metrics
        self._companies = companies
        self._catalog = catalog

    @staticmethod
    def detect_metrics(text: str) -> tuple[str, ...]:
        breakdowns = tuple(key for key, pattern in _BREAKDOWN if pattern.search(text))
        # "Revenue by geography" asks for the split, not for the total.
        totals = tuple(key for key, pattern in _TOTALS
                       if pattern.search(text) and not (breakdowns and key == "revenue"))
        return tuple(key for key in breakdowns + totals)

    def find(self, question: Question, retrieval: RetrievalResult,
             name_terms: set[str]) -> list[VerifiedEvidence]:
        names = EvidenceValidationService.salient_terms(question.text, name_terms)
        if not retrieval.mentioned_company_ids and any(n.upper() not in ("EBIT", "PAT") for n in names):
            return []  # e.g. "Google's revenue": never offer another company's figure
        grouped: dict[tuple[str, str, int, str], list[FinancialMetric]] = {}
        for key in self.detect_metrics(question.text):
            if key not in self._catalog:
                continue
            for metric in self._metrics.list(metric_key=key, company_ids=retrieval.scope_company_ids):
                if (metric.is_validated and metric.extraction_method == ExtractionMethod.CURATED
                        and (not retrieval.scope_years or metric.financial_year in retrieval.scope_years)):
                    group = (key, metric.report_id, metric.pdf_page, metric.source_text)
                    grouped.setdefault(group, []).append(metric)
        result = []
        for index, ((key, report_id, page, quote), metrics) in enumerate(grouped.items()):
            first = metrics[0]
            # The report's own year is kept so year labels are checked against the cited report.
            chunk = DocumentChunk(
                chunk_id=f"{report_id}:p{page:04d}:verified:{key}:{index}", report_id=report_id,
                company_id=first.company_id, financial_year=first.financial_year, pdf_page=page,
                printed_page=first.printed_page, text=quote)
            result.append(VerifiedEvidence(chunk, tuple(self._fact(m) for m in metrics)))
        return result

    def _fact(self, metric: FinancialMetric) -> str:
        company = self._companies.get(metric.company_id)
        name = company.name if company else metric.company_id
        label = self._catalog[metric.metric_key].label
        if metric.dimension:
            label = f"{label} ({metric.dimension})"
        value = self._printed_value(metric)
        if metric.unit == "%":
            amount = f"{value}%"
        elif metric.unit.startswith("INR"):
            amount = f"₹{value}{metric.unit[3:]}"
        else:
            amount = f"{value} {metric.unit}"
        basis = (f", {metric.basis.value}"
                 if metric.basis in (StatementBasis.CONSOLIDATED, StatementBasis.STANDALONE)
                 and metric.metric_key not in ("employee_headcount", "attrition") else "")
        return f"{name}: {label} was {amount} ({metric.financial_year}{basis})."

    @staticmethod
    def _printed_value(metric: FinancialMetric) -> str:
        """The value exactly as printed in the quote (keeps the report's own commas)."""
        for token in _PRINTED.findall(metric.source_text):
            for text in (token, token.strip("()")):
                try:
                    if parse_number(text) == metric.value:
                        return text
                except ValueError:
                    continue
        return f"{metric.value:g}"
