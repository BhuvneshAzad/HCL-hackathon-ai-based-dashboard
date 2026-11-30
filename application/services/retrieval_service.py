"""Retrieval orchestration: scope resolution, vector search, lexical re-rank, balancing."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from application.services.text_utils import (content_phrases, content_terms, expand_query,
                                             phrase_coverage, term_coverage)
from domain.entities.company import Company
from domain.entities.document_chunk import ScoredChunk
from domain.entities.question import Question
from domain.interfaces.company_repository import CompanyRepository
from domain.interfaces.embedding_provider import EmbeddingProvider
from domain.interfaces.vector_store import SearchFilter, VectorStore
from domain.rules.financial_year import try_normalize_financial_year

_MAX_PASSAGES = 24  # total passages when several companies or years are searched


@dataclass(frozen=True)
class RetrievalResult:
    chunks: tuple[ScoredChunk, ...]
    scope_company_ids: tuple[str, ...]
    mentioned_company_ids: tuple[str, ...] = field(default_factory=tuple)
    scope_years: tuple[str, ...] = field(default_factory=tuple)
    out_of_scope_companies: tuple[str, ...] = field(default_factory=tuple)
    missing_years: tuple[str, ...] = field(default_factory=tuple)  # asked about, not selected


class RetrievalService:
    """Finds the evidence for a question.

    * Companies named in the question narrow the scope (within the user's selection).
    * A financial year written in the question narrows the scope the same way.
    * Each company and financial year is searched separately so none is crowded out.
    * Final ranking = vector similarity + ``lexical_weight`` × query-term coverage
      + ``phrase_weight`` × exact-phrase coverage ("operating margin" beats "operating" alone).
    """

    def __init__(self, embedder: EmbeddingProvider, vector_store: VectorStore,
                 company_repository: CompanyRepository, top_k: int = 6, per_company_k: int = 4,
                 candidate_k: int = 300, lexical_weight: float = 0.3,
                 phrase_weight: float = 0.2) -> None:
        self._embedder = embedder
        self._store = vector_store
        self._companies = company_repository
        self._top_k = top_k
        self._per_company_k = per_company_k
        self._candidate_k = candidate_k
        self._lexical_weight = lexical_weight
        self._phrase_weight = phrase_weight

    # ------------------------------------------------------------------ scope
    def detect_companies(self, text: str) -> tuple[str, ...]:
        found = []
        for company in self._companies.list():
            if any(self._mentions(text, name) for name in company.all_names() if name):
                found.append(company.company_id)
        return tuple(found)

    @staticmethod
    def _mentions(text: str, name: str) -> bool:
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text, re.I) is not None

    @staticmethod
    def _detect_years(text: str, available: tuple[str, ...] = ()) -> tuple[str, ...]:
        years = []
        pattern = (r"(?:FY|fiscal(?:\s+year)?)\s*'?\d{2,4}(?:\s*[-–/]\s*\d{2,4})?|\b20\d{2}\s*[-–/]\s*\d{2,4}\b")
        for raw in re.findall(pattern, text, re.I):
            normalised = try_normalize_financial_year(raw)
            if normalised and normalised not in years:
                years.append(normalised)
        # A bare "2026" is the year ending in 2026, but only if that report is selected
        # (a "2030 target" must not narrow the search).
        for raw in re.findall(r"\b20\d{2}\b", re.sub(pattern, " ", text, flags=re.I)):
            normalised = try_normalize_financial_year(raw)
            if normalised in available and normalised not in years:
                years.append(normalised)
        return tuple(years)

    def company_name_terms(self) -> set[str]:
        terms: set[str] = set()
        for company in self._companies.list():
            for name in company.all_names():
                terms.update(re.findall(r"[a-z0-9]+", name.lower()))
        return terms

    # ------------------------------------------------------------------ retrieval
    def retrieve(self, question: Question) -> RetrievalResult:
        mentioned = self.detect_companies(question.text)
        selection = question.company_ids
        if mentioned:
            scope = tuple(c for c in mentioned if not selection or c in selection)
            outside = tuple(c for c in mentioned if selection and c not in selection)
        else:
            scope, outside = selection, ()
        if mentioned and not scope:
            return RetrievalResult((), (), mentioned, (), outside)

        years = question.financial_years
        asked_years = self._detect_years(question.text, years)
        missing_years: tuple[str, ...] = ()
        if asked_years:
            missing_years = tuple(y for y in asked_years if years and y not in years)
            years = tuple(y for y in asked_years if y not in missing_years)
            if not years:
                return RetrievalResult((), scope, mentioned, (), outside, missing_years)

        name_terms = self.company_name_terms()
        query_vector = self._embedder.embed_query(expand_query(question.text, name_terms))
        terms = content_terms(question.text, exclude=name_terms)
        phrases = content_phrases(question.text, exclude=name_terms)

        company_groups = [(c,) for c in scope] if len(scope) > 1 else [scope]
        year_groups = [(y,) for y in years] if len(years) > 1 else [years]
        groups = [(c, y) for c in company_groups for y in year_groups]
        if len(groups) > 1:
            per_group = self._per_company_k if len(scope) > 1 else self._top_k
            per_group = max(2, min(per_group, _MAX_PASSAGES // len(groups)))
            results: list[ScoredChunk] = []
            for company_ids, group_years in groups:
                found = self._store.search(query_vector, self._candidate_k,
                                           SearchFilter(company_ids=company_ids, financial_years=group_years))
                results.extend(self._rerank(found, terms, phrases)[:per_group])
            ranked = sorted(results, key=lambda s: s.score, reverse=True)
        else:
            found = self._store.search(query_vector, self._candidate_k,
                                       SearchFilter(company_ids=scope, financial_years=years))
            ranked = self._rerank(found, terms, phrases)[: self._top_k]
        return RetrievalResult(tuple(ranked), scope, mentioned, years, outside, missing_years)

    def _rerank(self, found: list[ScoredChunk], terms: list[str],
                phrases: list[str]) -> list[ScoredChunk]:
        rescored = [ScoredChunk(s.chunk, s.score + self._lexical_weight * term_coverage(terms, s.chunk.text)
                                + self._phrase_weight * phrase_coverage(phrases, s.chunk.text))
                    for s in found]
        return sorted(rescored, key=lambda s: s.score, reverse=True)

    def companies(self) -> list[Company]:
        return self._companies.list()
