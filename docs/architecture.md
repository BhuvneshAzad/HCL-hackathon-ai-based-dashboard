# IT Insight AI – Architecture

> Grounded and simple beats elaborate and ungrounded.

IT Insight AI is a **modular monolith** organised by Clean Architecture. Dependencies
point inward only:

```
presentation ──► application ──► domain ◄── infrastructure
                      ▲                         │
                      └──── config/container ───┘   (composition root wires concretes)
```

| Layer | Folder | May import | Must not import |
|---|---|---|---|
| Domain | `domain/` | stdlib only | Streamlit, Gemini, FAISS, PyMuPDF, numpy |
| Application | `application/` | `domain` | any infrastructure module, Streamlit |
| Infrastructure | `infrastructure/` | `domain`, 3rd-party libs | `application`, `presentation` |
| Presentation | `presentation/` | `application` DTOs/use cases, Plotly, Streamlit | infrastructure, Gemini, FAISS |
| Composition root | `config/container.py` | everything | — |

`tests/unit/test_architecture.py` enforces the import rules automatically.

## 1. Module responsibilities

### Domain (`domain/`)
* **Entities** – `Company`, `AnnualReport`, `ReportPage`, `DocumentChunk`, `FinancialMetric`
  (+ `MetricDefinition`), `Question`, `Answer`, `Citation`.
* **Rules** – pure functions: financial-year normalisation (`rules/financial_year.py`),
  unit parsing / valid conversion (`rules/units.py`).
* **Interfaces (ports)** – small ABCs: `DocumentExtractor`, `EmbeddingProvider`,
  `VectorStore`, `LLMProvider`, `ReportRepository`, `MetricRepository`,
  `CompanyRepository`.
* **Exceptions** – `domain_exceptions.py`.

### Application (`application/`)
| Service | Responsibility |
|---|---|
| `DocumentProcessingService` | normalise text, detect printed page numbers, chunk pages with metadata |
| `FinancialAnalysisService` | find candidate pages per metric, LLM-assisted extraction, deterministic `MetricValidator` |
| `ComparisonService` | build comparable series, unit conversion, mismatch warnings |
| `RetrievalService` | query embedding, filtered vector search, lexical re-rank, per-company balancing |
| `RefusalService` | detect forecasts / investment advice / out-of-scope questions |
| `EvidenceValidationService` | sufficiency checks, numeric grounding of every claim |
| `CitationService` | validate evidence IDs against retrieved chunks, build citations from trusted metadata |
| `RAGService` | orchestrates the QA pipeline; chooses LLM or extractive answer generator |
| `answer_generators.py` | `LLMAnswerGenerator` (Gemini via `LLMProvider`) and `ExtractiveAnswerGenerator` (no LLM) |

Use cases (`application/use_cases/`) are thin entry points used by the UI:
`IngestReportUseCase`, `BuildSearchIndexUseCase`, `ExtractMetricsUseCase`,
`CompareCompaniesUseCase`, `AnswerQuestionUseCase`.

### Infrastructure (`infrastructure/`)
`PyMuPDFExtractor`, `SentenceTransformerProvider`, `HashingEmbeddingProvider` (offline
fallback), `FAISSVectorStore`, `GeminiProvider`, prompt builders, `JSONReportRepository`,
`JSONMetricRepository`, `JSONCompanyRepository`, `FileStorage`.

### Presentation (`presentation/streamlit/`)
Pages: Dashboard, Report Library, AI Assistant, About. Components only render DTOs.

## 2. Data contracts

```text
Company            company_id, name, nse_symbol, aliases
AnnualReport       report_id, company_id, title, financial_year, file_path, source_url,
                   download_date, page_count, status, empty_pages, indexed, sha256
ReportPage         report_id, pdf_page (1-based), text, printed_page|None, tables
DocumentChunk      chunk_id = "{report_id}:p{pdf_page:04d}:c{n:02d}", report_id, company_id,
                   financial_year, pdf_page, printed_page, text
FinancialMetric    metric_id, company_id, metric_key, value, unit, financial_year, basis,
                   report_id, pdf_page, printed_page, source_text, dimension,
                   extraction_method, extraction_status, validation_status, validation_notes
Citation           chunk_id, report_id, company_name, report_title, financial_year,
                   pdf_page, printed_page, excerpt
Answer             question, text, status, citations, unsupported_parts, provider, notices
```

Financial years are always normalised to `FY2024-25` form. Units are strings such as
`INR crore`, `USD million`, `%`, `employees`.

## 3. Pipelines

**Ingestion** – validate PDF → register report → PyMuPDF page extraction (PDF page numbers
kept 1-based) → whitespace normalisation → printed page detection (report-wide offset
consensus, never guessed) → empty-page detection → *refuse* if the PDF looks scanned
(> `MAX_EMPTY_PAGE_RATIO` empty pages) → store pages → chunk with metadata → embed →
FAISS.

**Metric extraction** – candidate pages by keyword → values from either
(a) LLM structured extraction or (b) the team's curated entries in
`data/financial_data/curated_metrics.json` → **the same deterministic validator** for both:
the cited `source_text` must occur on the cited page and the value must occur inside the
`source_text`; unit and financial year must parse. Only `VALIDATED` metrics reach charts.

**Comparison** – one metric, one FY, many companies. Units are converted only within the
same currency (crore ↔ million ↔ billion ↔ lakh). INR and USD are never converted (no FX
rate is disclosed in a way the system can trust). Different bases (consolidated vs
standalone), FYs or units produce explicit warnings and the affected values are flagged.

**Question answering**

```
question → RefusalService (forecast / advice → exact not-found text)
         → RetrievalService (company / FY filter, vector + lexical re-rank, per-company balance)
         → EvidenceValidationService.pre-check (relevance threshold, salient-term coverage)
         → AnswerGenerator (Gemini JSON: claims + evidence IDs | extractive fallback)
         → CitationService (IDs must belong to retrieved chunks; metadata from repository)
         → EvidenceValidationService.post-check (every number in a claim must appear in its cited chunk)
         → Answer (validated claims only; otherwise "Not found in the provided annual reports.")
```

The final answer text is assembled **from validated claims only**, so an unsupported
sentence produced by the LLM cannot reach the user.

## 4. Key decisions
1. **Validated claims, not free text** – the LLM returns claims + evidence IDs; the app
   rebuilds the answer from claims that pass citation and numeric checks.
2. **One validator for every metric source** – LLM-extracted and team-curated figures must
   both be literally present on the cited page.
3. **No cross-currency conversion** – mismatches are disclosed, not "fixed".
4. **Visible fallbacks** – if Gemini fails the extractive generator answers and the UI says
   so; if sentence-transformers cannot load, the hashing embedder is used and shown in the
   sidebar. Index metadata records the embedder so a mismatched index is rejected.
5. **ABC ports + constructor injection** – swapping Gemini→OpenAI or FAISS→Chroma means a
   new class and one line in `config/container.py`.

## 5. Extending
* **New company** – add to `data/companies.json`, drop the PDF in, ingest.
* **New metric** – add a `MetricDefinition` in `config/metric_catalog.py`.
* **New LLM / vector DB** – implement `LLMProvider` / `VectorStore`, register in container.

## 6. Team ownership (no overlapping files)
| Member | Owns |
|---|---|
| 1 Document & Data | `domain/entities/{company,annual_report,report_page,document_chunk,financial_metric}.py`, `domain/rules/`, `domain/interfaces/document_extractor.py`, `infrastructure/extraction/`, `application/services/{document_processing_service,financial_analysis_service}.py`, `application/use_cases/{ingest_report,extract_metrics}.py`, `config/metric_catalog.py` |
| 2 AI & RAG | `domain/interfaces/{llm_provider,embedding_provider,vector_store}.py`, `infrastructure/{llm,embeddings,vector_store}/`, `application/services/{rag_service,retrieval_service,answer_generators}.py`, `application/use_cases/build_search_index.py` |
| 3 Frontend | `presentation/`, `app.py` |
| 4 Integration & QA | `config/{settings,container,logging_config}.py`, `domain/entities/{question,answer,citation}.py`, `domain/interfaces/*repository.py`, `infrastructure/persistence/`, `application/services/{citation_service,evidence_validation_service,refusal_service,comparison_service}.py`, `application/use_cases/{answer_question,compare_companies}.py`, `application/dto/`, `tests/`, docs |
