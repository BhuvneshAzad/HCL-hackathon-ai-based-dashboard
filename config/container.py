"""Composition root: the only place that knows which concrete classes are used.

Swapping Gemini for another LLM, or FAISS for another vector store, is a change here.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from application.services.answer_generators import ExtractiveAnswerGenerator, LLMAnswerGenerator
from application.services.citation_service import CitationService
from application.services.comparison_service import ComparisonService
from application.services.document_processing_service import (Chunker, DocumentProcessingService,
                                                               PrintedPageDetector, TextNormalizer)
from application.services.evidence_validation_service import EvidenceValidationService
from application.services.financial_analysis_service import (CandidatePageFinder, FinancialAnalysisService,
                                                              MetricValidator)
from application.services.rag_service import RAGService
from application.services.refusal_service import RefusalService
from application.services.retrieval_service import RetrievalService
from application.services.verified_metric_service import VerifiedMetricService
from application.use_cases.answer_question import AnswerQuestionUseCase
from application.use_cases.build_search_index import BuildSearchIndexUseCase
from application.use_cases.compare_companies import CompareCompaniesUseCase
from application.use_cases.extract_metrics import ExtractMetricsUseCase
from application.use_cases.ingest_report import IngestReportUseCase
from application.use_cases.report_library import ReportLibraryUseCase
from config.logging_config import configure_logging
from config.metric_catalog import METRIC_CATALOG
from config.settings import Settings
from domain.exceptions.domain_exceptions import EmbeddingError
from domain.interfaces.embedding_provider import EmbeddingProvider
from domain.interfaces.llm_provider import LLMProvider
from infrastructure.embeddings.sentence_transformer import HashingEmbeddingProvider, SentenceTransformerProvider
from infrastructure.extraction.pymupdf_extractor import PyMuPDFExtractor
from infrastructure.llm.gemini_provider import GeminiProvider
from infrastructure.llm.prompts.answer_prompt import AnswerPromptBuilder
from infrastructure.llm.prompts.metric_extraction_prompt import MetricExtractionPromptBuilder
from infrastructure.persistence.file_storage import FileStorage
from infrastructure.persistence.json_metric_repository import JSONMetricRepository
from infrastructure.persistence.json_report_repository import JSONCompanyRepository, JSONReportRepository
from infrastructure.vector_store.faiss_store import FAISSVectorStore

logger = logging.getLogger(__name__)

# Provider-specific defaults for the minimum retrieval score (vector + lexical boost).
_DEFAULT_MIN_SCORE = {"sentence-transformers": 0.30, "hashing": 0.15}


@dataclass
class Container:
    settings: Settings
    ingest_report: IngestReportUseCase
    build_index: BuildSearchIndexUseCase
    extract_metrics: ExtractMetricsUseCase
    compare_companies: CompareCompaniesUseCase
    answer_question: AnswerQuestionUseCase
    report_library: ReportLibraryUseCase
    embedder_name: str
    llm_name: str
    llm_available: bool
    status_messages: list[str] = field(default_factory=list)


def _build_embedder(settings: Settings, messages: list[str]) -> EmbeddingProvider:
    if settings.embedding_provider == "hashing":
        return HashingEmbeddingProvider()
    try:
        return SentenceTransformerProvider(settings.embedding_model)
    except EmbeddingError as exc:
        messages.append(f"Semantic embeddings unavailable ({exc}). Using keyword (hashing) "
                        "embeddings instead – rebuild the index after fixing.")
        logger.warning(messages[-1])
        return HashingEmbeddingProvider()


def build_container(settings: Settings | None = None, *, embedder: EmbeddingProvider | None = None,
                    llm: LLMProvider | None = None) -> Container:
    """Wire the application. ``embedder``/``llm`` overrides are used by tests."""
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    messages: list[str] = []

    companies = JSONCompanyRepository(str(settings.companies_file))
    reports = JSONReportRepository(str(settings.metadata_dir), str(settings.extracted_dir))
    metrics = JSONMetricRepository(str(settings.metrics_file))
    files = FileStorage(str(settings.reports_dir))

    embedder = embedder or _build_embedder(settings, messages)
    vector_store = FAISSVectorStore(str(settings.index_dir), embedder.name, embedder.dimension)
    if vector_store.load_warning:
        messages.append(vector_store.load_warning)
    llm = llm or GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.llm_temperature)
    if not llm.is_available():
        messages.append("GEMINI_API_KEY not set: answers use the extractive fallback and "
                        "LLM-assisted metric extraction is disabled.")

    processing = DocumentProcessingService(TextNormalizer(), PrintedPageDetector(),
                                           Chunker(settings.chunk_size, settings.chunk_overlap))
    build_index = BuildSearchIndexUseCase(processing, embedder, vector_store, reports, companies)
    ingest = IngestReportUseCase(PyMuPDFExtractor(settings.extract_tables), processing, reports, companies,
                                 files, build_index, settings.max_empty_page_ratio)

    analysis = FinancialAnalysisService(MetricValidator(reports), CandidatePageFinder(), llm,
                                        MetricExtractionPromptBuilder())
    extract = ExtractMetricsUseCase(analysis, reports, companies, metrics, METRIC_CATALOG)
    compare = CompareCompaniesUseCase(ComparisonService(metrics, reports, companies), companies, METRIC_CATALOG)

    min_score = settings.min_retrieval_score
    if min_score is None:
        min_score = _DEFAULT_MIN_SCORE["hashing" if embedder.name.startswith("hashing") else "sentence-transformers"]
    rag = RAGService(
        retrieval=RetrievalService(embedder, vector_store, companies, top_k=settings.top_k,
                                   per_company_k=settings.per_company_k),
        evidence_validation=EvidenceValidationService(min_score=min_score),
        citations=CitationService(reports, companies),
        refusal=RefusalService(),
        primary_generator=LLMAnswerGenerator(llm, AnswerPromptBuilder()),
        fallback_generator=ExtractiveAnswerGenerator(),
        verified_metrics=VerifiedMetricService(metrics, companies, METRIC_CATALOG))

    return Container(settings=settings, ingest_report=ingest, build_index=build_index,
                     extract_metrics=extract, compare_companies=compare,
                     answer_question=AnswerQuestionUseCase(rag),
                     report_library=ReportLibraryUseCase(reports, companies),
                     embedder_name=embedder.name, llm_name=llm.name, llm_available=llm.is_available(),
                     status_messages=messages)
