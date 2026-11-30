"""Metric validation (anti-fabrication) and comparison rules."""
import pytest

from application.services.comparison_service import ComparisonService
from application.services.financial_analysis_service import (FinancialAnalysisService, MetricValidator,
                                                              CandidatePageFinder, parse_number)
from config.metric_catalog import METRIC_CATALOG
from domain.entities.annual_report import AnnualReport, ReportStatus
from domain.entities.company import Company
from domain.entities.report_page import ReportPage
from infrastructure.persistence.json_metric_repository import JSONMetricRepository
from infrastructure.persistence.json_report_repository import JSONCompanyRepository, JSONReportRepository

REVENUE = METRIC_CATALOG["revenue"]


@pytest.fixture
def repos(tmp_path):
    reports = JSONReportRepository(str(tmp_path / "meta"), str(tmp_path / "pages"))
    companies = JSONCompanyRepository(str(tmp_path / "companies.json"))
    metrics = JSONMetricRepository(str(tmp_path / "metrics.json"))
    rows = {"A": ("Revenue from operations was ₹ 12,345 crore in FY 2024-25.", "Operating margin 24.6%"),
            "B": ("Consolidated revenue from operations was ₹ 98,765 million.", "Operating margin 21.0%"),
            "C": ("Revenue was US$ 3,210 million on a consolidated basis.", "EBIT margin 18.5%")}
    for cid, (p1, p2) in rows.items():
        companies.save(Company(cid, f"Company {cid}", cid))
        report = AnnualReport(f"{cid}_FY2024-25", cid, f"{cid} Annual Report", "FY2024-25", "x.pdf",
                              status=ReportStatus.EXTRACTED)
        reports.save(report)
        reports.save_pages(report.report_id, [ReportPage(report.report_id, 1, p1, "10"),
                                              ReportPage(report.report_id, 2, p2, "11")])
    return reports, companies, metrics


def _service(reports):
    return FinancialAnalysisService(MetricValidator(reports), CandidatePageFinder(), None, None)


def _entry(**overrides):
    entry = {"value": "12,345", "unit": "₹ crore", "financial_year": "FY 2024-25", "basis": "consolidated",
             "pdf_page": 1, "source_text": "Revenue from operations was ₹ 12,345 crore"}
    entry.update(overrides)
    return entry


@pytest.mark.parametrize("raw,value", [("2,40,893", 240893), ("24.6", 24.6), ("(1,234)", -1234), ("₹ 5", 5)])
def test_parse_number(raw, value):
    assert parse_number(raw) == value


def test_valid_curated_metric_passes(repos):
    reports, *_ = repos
    metric = _service(reports).validate_curated(_entry(), reports.get("A_FY2024-25"), REVENUE)
    assert metric.is_validated, metric.validation_notes
    assert (metric.value, metric.unit, metric.printed_page) == (12345, "INR crore", "10")


@pytest.mark.parametrize("override,reason", [
    ({"source_text": "Revenue was ₹ 99,999 crore"}, "not found verbatim"),     # fabricated quote
    ({"value": "13,000"}, "does not appear"),                                  # value not in quote
    ({"pdf_page": 2}, "not found verbatim"),                                   # wrong page
    ({"pdf_page": 40}, "does not exist"),                                      # page outside PDF
    ({"unit": "%"}, "does not match"),                                         # wrong unit kind
    ({"financial_year": "sometime"}, "Cannot interpret"),                      # ambiguous FY
])
def test_invalid_metrics_fail_with_reason(repos, override, reason):
    reports, *_ = repos
    metric = _service(reports).validate_curated(_entry(**override), reports.get("A_FY2024-25"), REVENUE)
    assert not metric.is_validated
    assert any(reason in note for note in metric.validation_notes)


def test_comparison_converts_same_currency_and_flags_other_currency(repos):
    reports, companies, metrics = repos
    service = _service(reports)
    records = [
        service.validate_curated(_entry(), reports.get("A_FY2024-25"), REVENUE),
        service.validate_curated(_entry(value="98,765", unit="₹ million",
                                        source_text="revenue from operations was ₹ 98,765 million"),
                                 reports.get("B_FY2024-25"), REVENUE),
        service.validate_curated(_entry(value="3,210", unit="US$ million",
                                        source_text="Revenue was US$ 3,210 million"), reports.get("C_FY2024-25"), REVENUE),
    ]
    assert all(r.is_validated for r in records), [r.validation_notes for r in records]
    metrics.save_many(records)
    dto = ComparisonService(metrics, reports, companies).compare(REVENUE, ("A", "B", "C"), "FY2024-25")
    rows = {r.company_id: r for r in dto.rows}
    assert dto.display_unit == "INR crore"
    assert rows["B"].display_value == pytest.approx(9876.5) and rows["B"].comparable
    assert not rows["C"].comparable and rows["C"].display_value is None
    assert {r.company_id for r in dto.chart_rows} == {"A", "B"}
    assert any("cannot be converted" in w for w in dto.warnings)
    assert all(r.pdf_page == 1 and r.report_title.endswith("Annual Report") for r in dto.rows)


def test_comparison_reports_missing_and_failed_values(repos):
    reports, companies, metrics = repos
    bad = _service(reports).validate_curated(_entry(value="1"), reports.get("A_FY2024-25"), REVENUE)
    metrics.save_many([bad])
    dto = ComparisonService(metrics, reports, companies).compare(REVENUE, ("A", "B"), "FY2024-25")
    assert dto.chart_rows == ()
    assert set(dto.missing_companies) == {"A", "B"}
    assert any("failed validation" in w for w in dto.warnings)


def test_comparison_prefers_consolidated_and_warns_on_mixed_basis(repos):
    reports, companies, metrics = repos
    service = _service(reports)
    a_cons = service.validate_curated(_entry(), reports.get("A_FY2024-25"), REVENUE)
    a_std = service.validate_curated(_entry(basis="standalone"), reports.get("A_FY2024-25"), REVENUE)
    b_std = service.validate_curated(_entry(value="98,765", unit="₹ million", basis="standalone",
                                            source_text="revenue from operations was ₹ 98,765 million"),
                                     reports.get("B_FY2024-25"), REVENUE)
    metrics.save_many([a_cons, a_std, b_std])
    dto = ComparisonService(metrics, reports, companies).compare(REVENUE, ("A", "B"), "FY2024-25")
    assert {r.company_id: r.basis for r in dto.rows} == {"A": "consolidated", "B": "standalone"}
    assert any("mix accounting bases" in w for w in dto.warnings)
