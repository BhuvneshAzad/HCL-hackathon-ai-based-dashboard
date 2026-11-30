"""Evidence sufficiency (before generation) and claim grounding (after generation).

Vector similarity is treated as only one signal. A question is answered only if:
1. relevant chunks were retrieved above a minimum score;
2. every unfamiliar proper noun in the question (e.g. "Google") occurs in the evidence;
3. at least some of the question's content terms occur in the evidence;
and each generated claim is kept only if every figure in it is printed in its cited chunks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from application.services.retrieval_service import RetrievalResult
from application.services.text_utils import content_terms, is_year_like, numbers_in, term_coverage
from domain.entities.document_chunk import DocumentChunk
from domain.entities.question import Question
from domain.rules.financial_year import try_normalize_financial_year

_QUESTION_WORDS = frozenset("""what which who whom whose when where why how is are was were did does do
can could should would will may might please tell list give show explain describe compare summarize
summarise according provide name identify find in on for of the and or between across vs versus
annual report reports fy fiscal""".split())

# "FY2025-26", "2025-26", "FY25-26", "FY26", "fiscal 2026" (but not "2025-26.5" or "2025-26%").
_YEAR_LABEL = re.compile(r"(?<![\w.,])(?:(?:(?:FY|fiscal(?:\s+year)?)\s*)?20\d{2}\s*[-–/]\s*(?:20)?\d{2}"
                         r"|FY\s*'?\d{2}\s*[-–/]\s*\d{2}|FY\s*'?\d{2}"
                         r"|(?:FY|fiscal(?:\s+year)?)\s*20\d{2})(?![\w%]|[.,]\d)", re.I)


@dataclass(frozen=True)
class SufficiencyResult:
    sufficient: bool
    reason: str = ""


@dataclass(frozen=True)
class ClaimCheck:
    supported: bool
    reason: str = ""


class EvidenceValidationService:

    def __init__(self, min_score: float, min_term_coverage: float = 0.2) -> None:
        self._min_score = min_score
        self._min_coverage = min_term_coverage

    # ------------------------------------------------------------------ before generation
    def assess_retrieval(self, question: Question, retrieval: RetrievalResult,
                         known_name_terms: set[str]) -> SufficiencyResult:
        if retrieval.out_of_scope_companies and not retrieval.scope_company_ids:
            return SufficiencyResult(False, "The company asked about is not among the selected reports.")
        if not retrieval.chunks:
            return SufficiencyResult(False, "No relevant passages were retrieved from the selected reports.")
        best = max(s.score for s in retrieval.chunks)
        if best < self._min_score:
            return SufficiencyResult(False, f"Best retrieval score {best:.2f} is below the "
                                            f"threshold {self._min_score:.2f}.")
        evidence_text = "\n".join(s.chunk.text for s in retrieval.chunks).lower()
        missing = [t for t in self.salient_terms(question.text, known_name_terms)
                   if t.lower() not in evidence_text]
        if missing:
            return SufficiencyResult(False, "The reports do not mention: " + ", ".join(missing) + ".")
        terms = content_terms(question.text, exclude=known_name_terms)
        if terms and term_coverage(terms, evidence_text) < self._min_coverage:
            return SufficiencyResult(False, "Retrieved passages do not address the question's key terms.")
        return SufficiencyResult(True)

    @staticmethod
    def salient_terms(text: str, known_name_terms: set[str]) -> list[str]:
        """Capitalised words that are not question words or known company names.

        The first word is skipped (capitalised by grammar). Possessives are stripped.
        """
        words = re.findall(r"[A-Za-z][A-Za-z0-9&.\-]*(?:'s|’s)?", text)
        salient = []
        for index, word in enumerate(words):
            base = re.sub(r"('s|’s)$", "", word).rstrip(".")
            if index == 0 or not base[:1].isupper() or len(base) < 3 or any(ch.isdigit() for ch in base):
                continue
            lower = base.lower()
            parts = set(re.findall(r"[a-z0-9]+", lower))
            if lower in _QUESTION_WORDS or parts <= known_name_terms:
                continue
            if base not in salient:
                salient.append(base)
        return salient

    # ------------------------------------------------------------------ after generation
    @staticmethod
    def check_claim(statement: str, cited_chunks: list[DocumentChunk]) -> ClaimCheck:
        if not statement.strip():
            return ClaimCheck(False, "Empty statement.")
        if not cited_chunks:
            return ClaimCheck(False, "No valid citation.")
        evidence_numbers = set()
        for chunk in cited_chunks:
            evidence_numbers.update(numbers_in(chunk.text))
        evidence_text = " ".join(c.text for c in cited_chunks).replace(",", "")
        # A year label is not a figure, but it must be the cited report's year or be printed in
        # the passage. This stops one year's figure from being presented as another year's.
        known_years = {chunk.financial_year for chunk in cited_chunks}
        known_years.update(filter(None, (try_normalize_financial_year(m.group())
                                         for m in _YEAR_LABEL.finditer(evidence_text))))
        for match in _YEAR_LABEL.finditer(statement):
            year = try_normalize_financial_year(match.group())
            if year is None or year in known_years:
                continue
            if re.search(rf"(?<!\d){int(year[2:6]) + 1}(?!\d)", evidence_text):  # e.g. "31 March 2025"
                known_years.add(year)
                continue
            return ClaimCheck(False, f"Year '{match.group()}' does not match the cited evidence.")
        figures = _YEAR_LABEL.sub(
            lambda m: " " if try_normalize_financial_year(m.group()) in known_years else m.group(), statement)
        for number in numbers_in(figures):
            if is_year_like(number) or number in evidence_numbers:
                continue
            if re.search(rf"(?<![\d.]){re.escape(number)}(?![\d])", evidence_text):
                continue
            return ClaimCheck(False, f"Figure '{number}' is not present in the cited evidence.")
        return ClaimCheck(True)
