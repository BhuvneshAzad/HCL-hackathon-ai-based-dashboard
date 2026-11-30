# IT Insight AI – Annual Report Intelligence & Comparison Platform

HCLTech AI Hackathon · Use Case 2 (IT Companies in India) · NIT Kurukshetra

IT Insight AI compares NSE-listed Indian IT companies (TCS, Infosys, HCLTech) **using only their
official annual reports**:

* **R1 – Comparison dashboard:** validated metrics (revenue, operating margin, headcount, attrition,
  revenue by geography / vertical, net profit) compared in Plotly charts. Every value shows its
  company, financial year, unit, accounting basis, report and PDF/printed page.
* **R2 – Annual-report Q&A:** a RAG assistant that answers only from the selected reports, cites
  every claim, and otherwise replies exactly `Not found in the provided annual reports.`

> Grounded and simple beats elaborate and ungrounded.

## Architecture

Modular monolith with Clean Architecture (details and team ownership: [`docs/architecture.md`](docs/architecture.md)).

```
presentation/streamlit  →  application (use cases, services)  →  domain (entities, rules, ports)
                                                                   ↑
infrastructure (PyMuPDF, SentenceTransformers, FAISS, Gemini, JSON) ┘   wired in config/container.py
```

Key guarantees:

| Guarantee | Where it is enforced |
|---|---|
| A metric is shown only if its quoted text is printed on the cited page and contains the value | `application/services/financial_analysis_service.py` (`MetricValidator`) |
| INR and USD are never converted; basis / unit / segment mismatches are disclosed | `domain/rules/units.py`, `application/services/comparison_service.py` |
| LLM citations must reference retrieved evidence; citations are rebuilt from stored metadata | `application/services/citation_service.py` |
| Each claim's figures must appear in its cited passage, otherwise the claim is removed | `application/services/evidence_validation_service.py` |
| Forecasts / investment advice are refused | `application/services/refusal_service.py` |
| Layers do not import each other the wrong way | `tests/unit/test_architecture.py` |

## Technology stack

Python 3.11+ · Streamlit · Plotly · PyMuPDF · Pandas · Sentence Transformers (`all-MiniLM-L6-v2`)
· FAISS · Google Gemini via `google-genai` · python-dotenv · pytest · JSON/file persistence.

Gemini and FAISS sit behind the `LLMProvider` and `VectorStore` interfaces; another provider is a
new class plus one line in `config/container.py`.

## Installation

```bash
git clone <repo-url> && cd IT-INSIGHT-AI
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                 # then set GEMINI_API_KEY
```

The first run downloads the sentence-transformer model (~90 MB). Offline, the app falls back to a
keyword (hashing) embedder and says so in the sidebar; set `EMBEDDING_PROVIDER=hashing` to choose it
explicitly. Rebuild the index after switching embedders.

## Environment configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | – | Enables Gemini answers and Gemini-assisted metric extraction |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model id (check Google's current model list) |
| `EMBEDDING_PROVIDER` | `sentence_transformer` | or `hashing` |
| `TOP_K`, `PER_COMPANY_K` | 6, 4 | Passages retrieved (single / per company) |
| `MIN_RETRIEVAL_SCORE` | provider default | Evidence sufficiency threshold |
| `MAX_EMPTY_PAGE_RATIO` | 0.5 | Above this, a PDF is treated as scanned and refused |
| `EXTRACT_TABLES` | false | PyMuPDF table detection (slow on large reports) |

## Running

### 1. Add the official reports
1. Download the full annual reports from the company IR sites / NSE / BSE.
2. Put the PDFs in `data/annual_reports/`.
3. Fill `docs/source_register.csv` (title, FY, URL, download date, file name).
4. Ingest and index:
   ```bash
   python scripts/ingest_reports.py
   ```
   or upload them on the **Report Library** page.

### 2. Extract metrics
* **Gemini-assisted:** Report Library → Metrics → *Extract with Gemini*. Every proposal is validated
  against its page; rejected values are kept, flagged and never charted.
* **Curated:** copy `data/financial_data/curated_metrics.example.json` to `curated_metrics.json`, enter
  values copied from the PDF with the verbatim sentence/table row and PDF page, then
  `python scripts/ingest_reports.py --metrics` (or the *Validate curated metrics file* button).
  The *Find candidate pages* helper lists the pages most likely to hold each metric.

### 3. Launch
```bash
streamlit run app.py
```

### Tests
```bash
pytest            # 141 tests: unit + integration, no network or API key needed
```
Tests use synthetic PDFs of **fictional** companies (Alpha Infotech, Beta Systems, Gamma Digital)
and a scripted fake LLM, so they cover hallucinated figures, invented citations, Gemini failure,
scanned PDFs, missing files, ambiguous financial years and currency mismatches.

## Demonstration questions

| # | Question | Expected |
|---|---|---|
| 1 | What was TCS revenue in FY2025-26? | Figure with citation (verify against the PDF) |
| 1a | Compare TCS revenue in FY2024-25 and FY2025-26. | One cited figure per year |
| 2 | What was Infosys operating margin? | Figure with citation |
| 3 | What are HCLTech's disclosed AI initiatives? | Cited summary |
| 4 | What was Google's revenue? | `Not found in the provided annual reports.` |
| 5 | Predict TCS's stock price next year. | `Not found in the provided annual reports.` + scope notice |

Questions 1–3 must be checked against the real reports once ingested; the expected values are
deliberately not hard-coded.

## Source register

See [`docs/source_register.csv`](docs/source_register.csv) – **to be completed by the team** with
the official URLs and download dates. The Report Library page can export the register generated
from the ingested reports.

## Failed attempts and fixes

* Real annual-report PDFs and model weights could not be downloaded from the development sandbox
  (IR sites and Hugging Face blocked), so the pipeline was verified on synthetic fixture PDFs.
* Keyword-fallback answers first cut sentences at PDF line wraps and absorbed footer page numbers
  (“21.0%. 1”); fixed by joining wrapped lines and removing detected page-label lines.
* Generic terms (“employee”) outranked specific ones (“attrition”) in the fallback; fixed with IDF
  weighting and a small finance-synonym map.
* A rejected metric candidate could overwrite a validated record with the same key; rejected
  records now get their own ID.
* The ₹ glyph is not encodable in the fixture PDFs' built-in font (became “?”); fixtures use “INR”.
* Real FY2025-26 reports: the `26` in `FY2025-26` was checked as a figure, so valid claims were removed;
  the cited report's own year label is now ignored.
* Real FY2025-26 reports: legacy rupee fonts extracted as `H` or a backtick, and rotated Infosys tables were
  jumbled; both are fixed in the PDF extractor.
* Table passages lose their column headings, so figure answers were missing or ambiguous; curated metrics
  are now offered as labelled evidence with the verbatim quote (`verified_metric_service.py`).
* Two years of reports: `FY25-26` was read as FY2024-25, a second bare year was ignored, and one year could
  crowd out the other. Years are now detected together, searched separately and checked in every claim.

## Known limitations

* Scanned PDFs are refused (no OCR).
* Metric figures are only as complete as the extraction step: values Gemini cannot locate, or that
  the team has not curated, appear as missing-data warnings rather than estimates.
* Without Gemini, the fallback returns curated figures for matching figure questions; otherwise it returns
  verbatim sentences and may include an adjacent sentence.
* Page validation proves that a figure is printed on the page, not that it is the right figure. Check
  Gemini-extracted values by hand. Gemini extraction never replaces curated values for the same
  company, metric and year.
## Screenshot of model ui
<img width="1881" height="1011" alt="image" src="https://github.com/user-attachments/assets/b20c7a34-9fa7-4828-bdf8-2aba44133f62" />
<img width="1862" height="927" alt="image" src="https://github.com/user-attachments/assets/0a54d8e1-515a-4927-bb49-1d9225e2572d" />
<img width="1892" height="950" alt="image" src="https://github.com/user-attachments/assets/e4d43f09-3811-42af-9413-3d44aa59f2ea" />

