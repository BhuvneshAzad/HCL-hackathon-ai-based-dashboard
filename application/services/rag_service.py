"""Grounded question answering pipeline (provider-independent)."""
from __future__ import annotations

import logging

from application.services.answer_generators import AnswerGenerator, EvidenceItem, GenerationResult
from application.services.citation_service import CitationService
from application.services.evidence_validation_service import EvidenceValidationService
from application.services.refusal_service import RefusalService
from application.services.retrieval_service import RetrievalService
from application.services.verified_metric_service import VerifiedMetricService
from domain.entities.answer import Answer, AnswerStatus
from domain.entities.citation import Citation
from domain.entities.document_chunk import DocumentChunk
from domain.entities.question import Question
from domain.exceptions.domain_exceptions import LLMProviderError

logger = logging.getLogger(__name__)


class RAGService:
    """question → refusal gate → retrieval → sufficiency check → generation →
    citation validation → numeric grounding → answer built from validated claims only."""

    def __init__(self, retrieval: RetrievalService, evidence_validation: EvidenceValidationService,
                 citations: CitationService, refusal: RefusalService,
                 primary_generator: AnswerGenerator, fallback_generator: AnswerGenerator,
                 verified_metrics: VerifiedMetricService | None = None) -> None:
        self._retrieval = retrieval
        self._evidence = evidence_validation
        self._citations = citations
        self._refusal = refusal
        self._primary = primary_generator
        self._fallback = fallback_generator
        self._verified = verified_metrics

    @property
    def active_generator_name(self) -> str:
        return self._primary.name if self._primary.is_available() else self._fallback.name

    def answer(self, question: Question) -> Answer:
        decision = self._refusal.check(question)
        if decision:
            return Answer.not_found(question, declined=True, notices=(decision.reason,))

        retrieval = self._retrieval.retrieve(question)
        name_terms = self._retrieval.company_name_terms()
        sufficiency = self._evidence.assess_retrieval(question, retrieval, name_terms)
        year_notices = [f"No selected report for {', '.join(retrieval.missing_years)}."] \
            if retrieval.missing_years else []
        if not sufficiency.sufficient:
            return Answer.not_found(question, notices=(sufficiency.reason, *year_notices))

        verified = self._verified.find(question, retrieval, name_terms) if self._verified else []
        sources = [(v.chunk, v.facts) for v in verified] + [(s.chunk, ()) for s in retrieval.chunks]
        evidence = [EvidenceItem(f"E{i}", chunk, self._label(chunk), facts)
                    for i, (chunk, facts) in enumerate(sources, start=1)]
        result, provider, notices = self._generate(question, evidence, name_terms)
        notices.extend(year_notices)
        if result.status == "not_found" or not result.claims:
            return Answer.not_found(question, provider=provider, notices=tuple(notices))
        return self._assemble(question, result, evidence, provider, notices)

    # ------------------------------------------------------------------ helpers
    def _generate(self, question: Question, evidence: list[EvidenceItem],
                  name_terms: set[str]) -> tuple[GenerationResult, str, list[str]]:
        notices: list[str] = []
        if self._primary.is_available():
            try:
                return self._primary.generate(question.text, evidence, name_terms), self._primary.name, notices
            except LLMProviderError as exc:
                logger.error("Primary generator failed: %s", exc)
                notices.append(f"{self._primary.name} failed ({exc}); showing an extractive answer instead.")
        else:
            notices.append("No LLM configured; showing checked figures or verbatim report sentences.")
        return self._fallback.generate(question.text, evidence, name_terms), self._fallback.name, notices

    def _assemble(self, question: Question, result: GenerationResult, evidence: list[EvidenceItem],
                  provider: str, notices: list[str]) -> Answer:
        by_id: dict[str, DocumentChunk] = {e.evidence_id: e.chunk for e in evidence}
        citations: list[Citation] = []
        sentences: list[str] = []
        rejected = 0
        for claim in result.claims:
            built = self._citations.build(list(claim.evidence_ids), by_id)
            if built.invalid_ids:
                logger.warning("Discarded unverifiable evidence ids: %s", built.invalid_ids)
            if not built.citations:
                rejected += 1
                continue
            cited_chunks = [by_id[c_id] for c_id in claim.evidence_ids if c_id in by_id]
            check = self._evidence.check_claim(claim.statement, cited_chunks)
            if not check.supported:
                logger.info("Rejected claim: %s", check.reason)
                rejected += 1
                continue
            markers = []
            for citation in built.citations:
                if citation not in citations:
                    citations.append(citation)
                markers.append(f"[{citations.index(citation) + 1}]")
            sentences.append(f"{claim.statement.rstrip()} {''.join(markers)}")

        if rejected:
            notices.append(f"{rejected} generated statement(s) were removed because they could not be "
                           "verified against the cited report pages.")
        if not sentences:
            return Answer.not_found(question, provider=provider, notices=tuple(notices))
        status = (AnswerStatus.PARTIAL if result.status == "partial" or result.not_found_parts or rejected
                  else AnswerStatus.ANSWERED)
        return Answer(question=question, text="\n\n".join(sentences), status=status,
                      citations=tuple(citations), unsupported_parts=result.not_found_parts,
                      provider=provider, notices=tuple(notices))

    def _label(self, chunk: DocumentChunk) -> str:
        citation = self._citations.from_chunk(chunk)
        return citation.label() if citation else f"{chunk.company_id} {chunk.financial_year} PDF p. {chunk.pdf_page}"
