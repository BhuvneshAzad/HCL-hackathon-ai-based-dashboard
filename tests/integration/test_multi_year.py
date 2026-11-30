"""Two financial years side by side: detection, retrieval, claim checks, metrics and chart."""
import json

import pytest

from application.services.evidence_validation_service import EvidenceValidationService
from application.services.retrieval_service import RetrievalService
from application.use_cases.ingest_report import IngestRequest
from domain.entities.document_chunk import DocumentChunk
from domain.exceptions.domain_exceptions import AmbiguousFinancialYearError
from domain.rules.financial_year import normalize_financial_year
from tests.conftest import FakeLLM, make_pdf

OLD, NEW = "FY2024-25", "FY2025-26"


@pytest.fixture
def two_years(ingested, tmp_path):
    """Alpha has FY2024-25 (24.6%) and FY2025-26 (25.9%) reports with curated margins."""
    def _build(llm=None):
        container = ingested(llm)
        pdf = make_pdf(tmp_path / "alpha_2025_26.pdf", [
            "Alpha Infotech Limited\nIntegrated Annual Report 2025-26\n(Synthetic test fixture)",
            "Financial performance\n\nOperating margin stood at 25.9% for the year."])
        container.ingest_report.execute(IngestRequest(str(pdf), "ALPHA", "Annual Report 2025-26", "2025-26"))
        path = tmp_path / "curated.json"
        path.write_text(json.dumps([{
            "report_id": f"ALPHA_{year}", "metric_key": "operating_margin", "value": value, "unit": "%",
            "financial_year": year, "basis": "consolidated", "pdf_page": 2,
            "source_text": f"Operating margin stood at {value}% for the year."}
            for year, value in ((OLD, "24.6"), (NEW, "25.9"))]), encoding="utf-8")
        assert container.extract_metrics.load_curated(str(path)).validated == 2
        return container
    return _build


# --------------------------------------------------------------------------- year detection
@pytest.mark.parametrize("raw,expected", [("FY25-26", NEW), ("FY 25-26", NEW), ("FY24-25", OLD),
                                          ("FY26", NEW), ("2025-2026", NEW)])
def test_short_year_ranges_use_both_parts(raw, expected):
    assert normalize_financial_year(raw) == expected


def test_short_range_over_several_years_is_ambiguous():
    with pytest.raises(AmbiguousFinancialYearError):
        normalize_financial_year("FY24-26")


@pytest.mark.parametrize("text,expected", [
    ("Compare TCS revenue in FY2024-25 and FY2025-26", {OLD, NEW}),
    ("Revenue in fiscal 2025 and 2026", {OLD, NEW}),
    ("Revenue from FY25 to FY26", {OLD, NEW}),
    ("Revenue in FY25-26", {NEW}),
    ("Revenue in 2026", {NEW}),
    ("What is the 2030 net-zero target?", set()),
    ("What was revenue?", set()),
])
def test_every_year_in_the_question_is_detected(text, expected):
    assert set(RetrievalService._detect_years(text, (OLD, NEW))) == expected


# --------------------------------------------------------------------------- claim checks
def _chunk(text, year):
    return DocumentChunk("c", f"A_{year}", "A", year, 3, None, text)


@pytest.mark.parametrize("label", ["FY2025-26", "FY25-26", "FY26", "fiscal 2026", "FY 2026"])
def test_old_figure_cannot_be_presented_as_new(label):
    check = EvidenceValidationService.check_claim
    statement = f"Operating margin was 24.6% in {label}."
    assert not check(statement, [_chunk("Operating margin 24.6% and 26.7% elsewhere", OLD)]).supported
    assert check(statement, [_chunk("Operating margin 24.6%", NEW)]).supported


def test_prior_year_column_is_allowed_when_the_year_is_printed():
    assert EvidenceValidationService.check_claim(
        "Revenue was 117,055 crore in FY2024-25.",
        [_chunk("31 March 2026 31 March 2025\nRevenue 130,144 117,055", NEW)]).supported


# --------------------------------------------------------------------------- answers
@pytest.mark.parametrize("question,present,absent", [
    ("What was Alpha operating margin in FY2024-25?", ["24.6%"], ["25.9%"]),
    ("What was Alpha operating margin in FY25-26?", ["25.9%"], ["24.6%"]),
    ("Compare Alpha operating margin in FY2024-25 and FY2025-26", ["24.6%", "25.9%"], []),
    ("What was Alpha operating margin?", ["24.6%", "25.9%"], []),
])
def test_answers_use_the_requested_years(two_years, question, present, absent):
    answer = two_years().answer_question.execute(question, ("ALPHA",), (OLD, NEW))
    assert all(p in answer.text for p in present) and not any(a in answer.text for a in absent)
    assert len({c.report_title for c in answer.citations}) == len(present)


def test_every_company_and_year_gets_passages(two_years):
    llm = FakeLLM()
    two_years(llm).answer_question.execute("Describe Alpha and Beta operating margin", (), (OLD, NEW))
    for report in ("Integrated Annual Report 2024-25", "Annual Report 2025-26", "Beta Systems"):
        assert report in llm.prompts[0]


def test_unavailable_year_is_reported(two_years):
    answer = two_years().answer_question.execute(
        "Compare Alpha operating margin in FY2022-23 and FY2025-26", ("ALPHA",), (OLD, NEW))
    assert "25.9%" in answer.text and "24.6%" not in answer.text
    assert any("No selected report for FY2022-23" in n for n in answer.notices)


# --------------------------------------------------------------------------- dashboard
def test_year_chart_keeps_years_separate_and_in_order(two_years):
    from presentation.streamlit.components.comparison_charts import build_year_figure

    compare = two_years().compare_companies
    assert compare.available_years("operating_margin") == [NEW, OLD]
    figure = build_year_figure([compare.execute("operating_margin", ("ALPHA",), y) for y in (NEW, OLD)])
    assert [(t.name, t.y[0]) for t in figure.data] == [(OLD, 24.6), (NEW, 25.9)]
    assert figure.data[0].marker.color != figure.data[1].marker.color
    assert "2025-26" in figure.data[1].customdata[0][0]


def test_segment_year_chart_is_horizontal_with_visible_names(ingested, tmp_path):
    from presentation.streamlit.components.comparison_charts import build_year_figure

    container = ingested()
    pdf = make_pdf(tmp_path / "alpha_2025_26.pdf", [
        "Alpha Infotech Limited\nAnnual Report 2025-26",
        "Revenue by geography (share of revenue)\nNorth America 53.0%\nEurope 29.0%"])
    container.ingest_report.execute(IngestRequest(str(pdf), "ALPHA", "Annual Report 2025-26", "2025-26"))
    path = tmp_path / "curated.json"
    path.write_text(json.dumps([{
        "report_id": f"ALPHA_{year}", "metric_key": "geographic_revenue_share", "value": value, "unit": "%",
        "financial_year": year, "basis": "consolidated", "pdf_page": page,
        "source_text": f"{name} {value}%", "dimension": name}
        for year, page, name, value in ((OLD, 5, "North America", "52.0"), (OLD, 5, "Europe", "30.0"),
                                        (NEW, 2, "North America", "53.0"), (NEW, 2, "Europe", "29.0"))]),
        encoding="utf-8")
    assert container.extract_metrics.load_curated(str(path)).validated == 4
    figure = build_year_figure([container.compare_companies.execute("geographic_revenue_share", ("ALPHA",), y)
                                for y in (OLD, NEW)])
    assert [dict(zip(t.y, t.x))["North America"] for t in figure.data] == [52.0, 53.0]
    assert all(t.orientation == "h" and "%{x:,.2f}" in t.hovertemplate for t in figure.data)
    assert figure.layout.yaxis.automargin and figure.layout.xaxis.automargin
