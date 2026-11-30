"""Detects questions the platform must not answer (forecasts, investment advice).

The platform analyses disclosures; it is not an investment adviser. These questions get
the mandated not-found text plus a short explanatory notice. Questions about *disclosed*
history (e.g. "What was the share price high in FY2024-25?") are not blocked.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from domain.entities.question import Question

_FORECAST_PATTERNS = (
    r"\bpredict(ion|ed|s|ing)?\b",
    r"\bforecast(s|ing)?\b",
    r"\b(stock|share)\s+price\b.*\b(next|future|tomorrow|will|target|expected|going to)\b",
    r"\b(target|fair)\s+(share\s+|stock\s+)?price\b",
    r"\bwill\b.*\b(stock|share)s?\b.*\b(rise|fall|go up|go down|increase|decrease|crash)\b",
)
_ADVICE_PATTERNS = (
    r"\bshould\s+(i|we|one)\s+(buy|sell|invest|hold|short)\b",
    r"\bbuy\s+or\s+sell\b",
    r"\binvestment\s+(advice|recommendation)s?\b",
    r"\brecommend\b.*\b(stock|share|invest)",
    r"\bstock\s+tips?\b",
    r"\b(is|are)\b.*\b(good|worth|better|best)\b.*\b(investment|buy|to invest)\b",
)


@dataclass(frozen=True)
class RefusalDecision:
    reason: str


class RefusalService:
    """Pure rule-based gate run *before* retrieval."""

    def __init__(self) -> None:
        self._forecast = [re.compile(p, re.I) for p in _FORECAST_PATTERNS]
        self._advice = [re.compile(p, re.I) for p in _ADVICE_PATTERNS]

    def check(self, question: Question) -> RefusalDecision | None:
        text = question.text
        if any(p.search(text) for p in self._forecast):
            return RefusalDecision("Forecasts and price predictions are outside the scope of the "
                                   "annual reports; IT Insight AI only reports disclosed information.")
        if any(p.search(text) for p in self._advice):
            return RefusalDecision("Investment recommendations are not provided; IT Insight AI is a "
                                   "document analysis platform, not an investment adviser.")
        return None
