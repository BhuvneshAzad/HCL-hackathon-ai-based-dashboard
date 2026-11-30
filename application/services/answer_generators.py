"""Answer generators: turn a question + labelled evidence into claims with evidence ids.

* :class:`LLMAnswerGenerator` – any :class:`LLMProvider` (Gemini by default), structured JSON.
* :class:`ExtractiveAnswerGenerator` – no LLM; returns verbatim evidence sentences.
"""
from __future__ import annotations

import json
import math
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Protocol

from application.services.evidence_validation_service import EvidenceValidationService
from application.services.text_utils import content_terms, term_coverage
from domain.entities.document_chunk import DocumentChunk
from domain.exceptions.domain_exceptions import LLMProviderError
from domain.interfaces.llm_provider import LLMProvider


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    chunk: DocumentChunk
    source_label: str
    verified_facts: tuple[str, ...] = ()  # what the figures in a team-checked quote mean


@dataclass(frozen=True)
class GeneratedClaim:
    statement: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class GenerationResult:
    status: str  # answered | partial | not_found
    claims: tuple[GeneratedClaim, ...]
    not_found_parts: tuple[str, ...] = field(default_factory=tuple)


class AnswerGenerator(ABC):

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def generate(self, question: str, evidence: list[EvidenceItem],
                 excluded_terms: set[str] | None = None) -> GenerationResult: ...


class AnswerPromptBuilder(Protocol):
    system_instruction: str

    def build(self, question: str, evidence: list[tuple[str, str, str]]) -> str: ...


class LLMAnswerGenerator(AnswerGenerator):

    def __init__(self, llm: LLMProvider, prompt_builder: AnswerPromptBuilder) -> None:
        self._llm = llm
        self._prompts = prompt_builder

    @property
    def name(self) -> str:
        return self._llm.name

    def is_available(self) -> bool:
        return self._llm.is_available()

    def generate(self, question: str, evidence: list[EvidenceItem],
                 excluded_terms: set[str] | None = None) -> GenerationResult:
        prompt = self._prompts.build(question, [(e.evidence_id, self._source(e), e.chunk.text) for e in evidence])
        raw = self._llm.generate(prompt, system_instruction=self._prompts.system_instruction, json_output=True)
        return self.parse(raw)

    @staticmethod
    def _source(item: EvidenceItem) -> str:
        if not item.verified_facts:
            return item.source_label
        return f"{item.source_label}\nVERIFIED FACTS: {' '.join(item.verified_facts)}"

    @staticmethod
    def parse(raw: str) -> GenerationResult:
        text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMProviderError(f"LLM returned malformed JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise LLMProviderError("LLM JSON is not an object.")
        status = str(data.get("status", "not_found")).lower()
        claims = []
        for item in data.get("claims") or []:
            if not isinstance(item, dict):
                continue
            ids = item.get("evidence_ids") or []
            ids = [ids] if isinstance(ids, str) else ids
            claims.append(GeneratedClaim(str(item.get("statement", "")).strip(),
                                         tuple(str(i).strip().strip("[]") for i in ids)))
        parts = tuple(str(p) for p in (data.get("not_found_parts") or []) if str(p).strip())
        return GenerationResult(status if status in ("answered", "partial", "not_found") else "not_found",
                                tuple(claims), parts)


class ExtractiveAnswerGenerator(AnswerGenerator):
    """Returns team-checked facts when they match a figure question; otherwise the verbatim
    evidence sentences that best cover the question's terms. Every figure is printed in the report."""

    def __init__(self, max_sentences: int = 3, min_coverage: float = 0.34) -> None:
        self._max = max_sentences
        self._min_coverage = min_coverage

    @staticmethod
    def _sentences(text: str, max_chars: int = 450) -> list[str]:
        """Sentences with PDF line-wraps joined; blank lines stay paragraph breaks."""
        result = []
        # A short line without end punctuation (a heading or table label) ends a block.
        text = re.sub(r"(?m)^([^\n.!?:;]{1,60})\n(?=[A-Z])", r"\1\n\n", text)
        for paragraph in re.split(r"\n\s*\n", text):
            joined = re.sub(r"\s*\n\s*", " ", paragraph).strip()
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", joined):
                sentence = sentence.strip()
                if 25 <= len(sentence) <= max_chars:
                    result.append(sentence)
        return result

    @property
    def name(self) -> str:
        return "extractive (no LLM)"

    def is_available(self) -> bool:
        return True

    def generate(self, question: str, evidence: list[EvidenceItem],
                 excluded_terms: set[str] | None = None) -> GenerationResult:
        terms = content_terms(question, exclude=excluded_terms or set())
        wants_number = bool(re.search(r"\b(how (much|many)|what (was|is|were)|revenue|margin|headcount|"
                                      r"attrition|employees|percentage|growth|profit)\b", question, re.I))
        # Keyword matching cannot tell whose figure a sentence reports, so a figure question about
        # an unknown name only ("Google's revenue") is refused, and other names must be in the sentence.
        known = excluded_terms or set()
        names = EvidenceValidationService.salient_terms(question, known)
        asks_known_company = bool(known & set(re.findall(r"[a-z0-9]+", question.lower())))
        if names and wants_number and not asks_known_company:
            return GenerationResult("not_found", ())
        facts = tuple(GeneratedClaim(fact, (item.evidence_id,))
                      for item in evidence for fact in item.verified_facts)
        if facts and re.match(r"\s*(what|how (much|many)|compare|show|list|give)\b", question, re.I):
            return GenerationResult("answered", facts)
        candidates: list[tuple[str, EvidenceItem]] = []
        rank = {item.evidence_id: i for i, item in enumerate(evidence)}
        for item in evidence:
            for sentence in self._sentences(item.chunk.text):
                if (term_coverage(terms, sentence) >= self._min_coverage
                        and all(name.lower() in sentence.lower() for name in names)):
                    candidates.append((sentence, item))
        # IDF over candidate sentences: specific terms ("attrition") outweigh generic ones.
        n = len(candidates) or 1
        df = {t: sum(1 for sent, _ in candidates if term_coverage([t], sent) > 0) for t in terms}
        idf = {t: math.log(1 + n / (1 + df[t])) for t in terms}
        total = sum(idf.values()) or 1.0
        scored: list[tuple[float, str, EvidenceItem]] = []
        for sentence, item in candidates:
            weight = sum(idf[t] for t in terms if term_coverage([t], sentence) > 0) / total
            bonus = 0.15 if wants_number and re.search(r"\d", sentence) else 0.0
            bonus += 0.2 * (1 - rank[item.evidence_id] / max(1, len(evidence)))  # retrieval rank
            scored.append((weight + bonus, sentence, item))
        scored.sort(key=lambda s: s[0], reverse=True)

        # Best sentence per company first (multi-company questions), then the rest.
        companies = list(dict.fromkeys(item.chunk.company_id for _, _, item in scored))
        limit = max(self._max, len(companies))
        ordered = [next(s for s in scored if s[2].chunk.company_id == c) for c in companies]
        ordered += [s for s in scored if s not in ordered]
        claims, seen = [], set()
        for _, sentence, item in ordered:
            if sentence in seen:
                continue
            seen.add(sentence)
            claims.append(GeneratedClaim(sentence, (item.evidence_id,)))
            if len(claims) >= limit:
                break
        return GenerationResult("answered" if claims else "not_found", tuple(claims))
