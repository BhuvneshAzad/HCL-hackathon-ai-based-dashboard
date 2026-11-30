"""End-to-end: PDF → pages → index → questions, and metrics → comparison → chart.

Uses synthetic reports of fictional companies (see tests/conftest.py).
"""
import json
import re

import pytest

from application.use_cases.ingest_report import IngestRequest
from domain.entities.answer import NOT_FOUND_MESSAGE
from domain.exceptions.domain_exceptions import (AmbiguousFinancialYearError, CompanyNotFoundError,
                                                 InvalidDocumentError, LLMProviderError, ScannedDocumentError)
from tests.conftest import FakeLLM, make_pdf


# --------------------------------------------------------------------------- ingestion
def test_ingestion_extracts_pages_and_builds_index(ingested):
    container = ingested()
    reports = {r.report_id: r for r in container.report_library.list_reports()}
    assert set(reports) == {"ALPHA_FY2024-25", "BETA_FY2024-25", "GAMMA_FY2024-25"}
    alpha = reports["ALPHA_FY2024-25"]
    assert alpha.page_count == 7 and alpha.empty_pages == [7] and alpha.status.value == "partial"
    assert alpha.indexed and alpha.sha256
    page = container.report_library.page("ALPHA_FY2024-25", 2)
    assert page.printed_page == "1" and "12,345 crore" in page.text
    assert "Alpha Infotech,ALPHAINF,Integrated Annual Report 2024-25,FY2024-25" in container.report_library.source_register_csv()


def test_scanned_pdf_is_refused_not_silently_indexed(make_container, tmp_path):
    container = make_container()
    pdf = make_pdf(tmp_path / "scan.pdf", ["", "", "", "Tiny text page here ok"])
    with pytest.raises(ScannedDocumentError):
        container.ingest_report.execute(IngestRequest(str(pdf), "ALPHA", "AR", "2024-25"))
    report = container.report_library.list_reports()[0]
    assert report.status.value == "failed" and not report.indexed


@pytest.mark.parametrize("kwargs,error", [
    ({"file_path": "/nope/missing.pdf"}, InvalidDocumentError),
    ({"company_id": "GOOGLE"}, CompanyNotFoundError),
    ({"financial_year": "recent"}, AmbiguousFinancialYearError),
])
def test_ingestion_input_errors(make_container, pdf_dir, kwargs, error):
    request = dict(file_path=str(pdf_dir / "alpha_ar_2024_25.pdf"), company_id="ALPHA", title="AR",
                   financial_year="2024-25")
    request.update(kwargs)
    with pytest.raises(error):
        make_container().ingest_report.execute(IngestRequest(**request))


def test_reingestion_replaces_index_entries(ingested, pdf_dir):
    container = ingested()
    store = container.answer_question._rag._retrieval._store
    before = store.count()
    container.ingest_report.execute(IngestRequest(str(pdf_dir / "alpha_ar_2024_25.pdf"), "ALPHA", "AR", "2024-25"))
    assert store.count() == before


# --------------------------------------------------------------------------- QA – extractive fallback
@pytest.mark.parametrize("question,expected,company", [
    ("What was Alpha Infotech revenue in the selected financial year?", "12,345 crore", "Alpha Infotech"),
    ("What was Beta operating margin?", "21.0%", "Beta Systems"),
    ("What are Gamma's disclosed AI initiatives?", "GammaAI Labs", "Gamma Digital"),
])
def test_answerable_questions_have_verified_citations(ingested, question, expected, company):
    answer = ingested().answer_question.execute(question)
    assert answer.status in ("answered", "partial")
    assert expected in answer.text
    assert answer.citations and all(c.company_name == company for c in answer.citations)
    for c in answer.citations:
        assert c.pdf_page >= 1 and c.report_title and c.financial_year == "FY2024-25"
    assert re.search(r"\[\d+\]", answer.text)


@pytest.mark.parametrize("question", ["What was Google's revenue?", "Predict Alpha's stock price next year.",
                                      "What is the capital of France?", "Should I buy Beta shares?",
                                      "What was Alpha revenue in FY2019-20?"])
def test_unanswerable_questions_return_exact_not_found(ingested, question):
    answer = ingested().answer_question.execute(question)
    assert answer.text == NOT_FOUND_MESSAGE
    assert answer.citations == ()


def test_company_outside_selection_is_not_answered(ingested):
    answer = ingested().answer_question.execute("What was Beta operating margin?", company_ids=("ALPHA",))
    assert answer.text == NOT_FOUND_MESSAGE


def test_multi_company_question_cites_every_company(ingested):
    answer = ingested().answer_question.execute("Compare employee attrition of Alpha, Beta and Gamma")
    assert {c.company_name for c in answer.citations} == {"Alpha Infotech", "Beta Systems", "Gamma Digital"}
    for figure in ("12.8%", "14.2%", "13.1%"):
        assert figure in answer.text


# --------------------------------------------------------------------------- QA – LLM path
def _evidence_id_for(prompt: str, needle: str) -> str:
    for block in prompt.split("\n---\n"):
        if needle in block:
            return re.search(r"\[(E\d+)\]", block).group(1)
    raise AssertionError(f"{needle!r} not in evidence")


def test_llm_answer_with_valid_evidence_is_accepted(ingested):
    def responder(prompt):
        eid = _evidence_id_for(prompt, "24.6%")
        return json.dumps({"status": "answered", "claims": [
            {"statement": "Alpha Infotech's operating margin was 24.6% in FY 2024-25.", "evidence_ids": [eid]}]})
    llm = FakeLLM(responder)
    answer = ingested(llm).answer_question.execute("What was Alpha operating margin?")
    assert answer.status == "answered" and "24.6%" in answer.text and answer.provider == "fake-llm"
    assert answer.citations[0].pdf_page == 2
    assert "EVIDENCE PASSAGES" in llm.prompts[0]  # retrieval → LLM handoff happened


def test_llm_hallucinated_figure_and_invented_citation_are_removed(ingested):
    def responder(prompt):
        eid = _evidence_id_for(prompt, "24.6%")
        return json.dumps({"status": "answered", "claims": [
            {"statement": "Alpha's operating margin was 31.2%.", "evidence_ids": [eid]},   # number not in evidence
            {"statement": "Alpha's margin was 24.6%.", "evidence_ids": ["E99"]},           # invented id
        ]})
    answer = ingested(FakeLLM(responder)).answer_question.execute("What was Alpha operating margin?")
    assert answer.text == NOT_FOUND_MESSAGE
    assert any("removed" in n for n in answer.notices)


def test_llm_partial_answer_keeps_only_supported_claims(ingested):
    def responder(prompt):
        eid = _evidence_id_for(prompt, "24.6%")
        return json.dumps({"status": "partial",
                           "claims": [{"statement": "Alpha's operating margin was 24.6%.", "evidence_ids": [eid]},
                                      {"statement": "Alpha's net profit was 2,100 crore.", "evidence_ids": [eid]}],
                           "not_found_parts": ["net profit"]})
    answer = ingested(FakeLLM(responder)).answer_question.execute("What was Alpha operating margin and net profit?")
    assert answer.status == "partial" and "24.6%" in answer.text and "2,100" not in answer.text
    assert answer.unsupported_parts == ("net profit",)


def test_llm_failure_falls_back_visibly(ingested):
    def responder(prompt):
        raise LLMProviderError("quota exceeded")
    answer = ingested(FakeLLM(responder)).answer_question.execute("What was Beta operating margin?")
    assert "21.0%" in answer.text and answer.provider.startswith("extractive")
    assert any("quota exceeded" in n for n in answer.notices)


# --------------------------------------------------------------------------- metrics → comparison → chart
def _curated_entries():
    return [
        {"report_id": "ALPHA_FY2024-25", "metric_key": "attrition", "value": "12.8", "unit": "%",
         "financial_year": "FY 2024-25", "basis": "not_applicable", "pdf_page": 3,
         "source_text": "Attrition (LTM, IT services) was 12.8% in FY 2024-25."},
        {"report_id": "BETA_FY2024-25", "metric_key": "attrition", "value": "14.2", "unit": "%",
         "financial_year": "FY 2024-25", "basis": "not_applicable", "pdf_page": 3,
         "source_text": "Voluntary attrition was 14.2%."},
        {"report_id": "GAMMA_FY2024-25", "metric_key": "attrition", "value": "13.1", "unit": "%",
         "financial_year": "FY 2024-25", "basis": "not_applicable", "pdf_page": 3,
         "source_text": "Attrition was 13.1% (LTM)."},
        {"report_id": "GAMMA_FY2024-25", "metric_key": "attrition", "value": "9.9", "unit": "%",  # fabricated
         "financial_year": "FY 2024-25", "basis": "standalone", "pdf_page": 3,
         "source_text": "Attrition was 9.9%."},
    ]


def test_curated_metrics_to_comparison_chart(ingested, tmp_path):
    from presentation.streamlit.components.comparison_charts import build_comparison_figure

    container = ingested()
    path = tmp_path / "curated.json"
    path.write_text(json.dumps(_curated_entries()), encoding="utf-8")
    summary = container.extract_metrics.load_curated(str(path))
    assert (summary.validated, summary.failed) == (3, 1)

    dto = container.compare_companies.execute("attrition", ("ALPHA", "BETA", "GAMMA"), "FY2024-25")
    assert {r.company_id: r.display_value for r in dto.chart_rows} == {"ALPHA": 12.8, "BETA": 14.2, "GAMMA": 13.1}
    assert dto.display_unit == "%" and dto.missing_companies == ()

    figure = build_comparison_figure(dto)
    assert list(figure.data[0].x) == ["Alpha Infotech", "Beta Systems", "Gamma Digital"]
    hover_sources = [row[0] for row in figure.data[0].customdata]
    assert all("PDF p. 3" in s for s in hover_sources)


def test_llm_assisted_metric_extraction_is_validated(ingested):
    def responder(prompt):
        return json.dumps({"metrics": [
            {"value": "24.6", "unit": "%", "financial_year": "FY 2024-25", "basis": "consolidated", "pdf_page": 2,
             "source_text": "Operating margin stood at 24.6% for the year.", "dimension": None},
            {"value": "26.0", "unit": "%", "financial_year": "FY 2024-25", "basis": "consolidated", "pdf_page": 2,
             "source_text": "Operating margin stood at 26.0% for the year.", "dimension": None}]})
    container = ingested(FakeLLM(responder))
    summary = container.extract_metrics.extract_with_llm("ALPHA_FY2024-25", ["operating_margin"])
    assert (summary.validated, summary.failed) == (1, 1)
    dto = container.compare_companies.execute("operating_margin", ("ALPHA",), "FY2024-25")
    assert [r.display_value for r in dto.chart_rows] == [24.6]
