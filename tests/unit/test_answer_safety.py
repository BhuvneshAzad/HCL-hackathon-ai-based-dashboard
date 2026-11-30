"""Refusal rules, evidence validation, citation validation and LLM output parsing."""
import json

import pytest

from application.services.answer_generators import LLMAnswerGenerator
from application.services.citation_service import CitationService
from application.services.evidence_validation_service import EvidenceValidationService
from application.services.refusal_service import RefusalService
from domain.entities.annual_report import AnnualReport
from domain.entities.company import Company
from domain.entities.document_chunk import DocumentChunk
from domain.entities.question import Question
from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import LLMProviderError
from infrastructure.llm.gemini_provider import GeminiProvider
from infrastructure.persistence.json_report_repository import JSONCompanyRepository, JSONReportRepository


@pytest.mark.parametrize("text", ["Predict TCS's stock price next year.", "Forecast Infosys revenue for FY27",
                                  "What is the target price for HCLTech?", "Should I buy Infosys shares?",
                                  "Is TCS a good investment?", "Will Infosys shares rise next month?"])
def test_forecasts_and_advice_are_refused(text):
    assert RefusalService().check(Question(text)) is not None


@pytest.mark.parametrize("text", ["What was TCS revenue in FY2024-25?", "What was the share price high in FY2024-25?",
                                  "What risks does Infosys disclose?", "What AI investments did HCLTech make?"])
def test_disclosure_questions_are_not_refused(text):
    assert RefusalService().check(Question(text)) is None


def test_salient_terms_find_unknown_companies_only():
    known = {"tcs", "infosys", "hcltech", "hcl", "technologies"}
    assert EvidenceValidationService.salient_terms("What was Google's revenue?", known) == ["Google"]
    assert EvidenceValidationService.salient_terms("What was TCS revenue in FY2024-25?", known) == []
    assert EvidenceValidationService.salient_terms("Compare Infosys and HCL Technologies attrition", known) == []


def _chunk(text, cid="E-chunk"):
    return DocumentChunk(cid, "A_FY2024-25", "A", "FY2024-25", 3, "1", text)


def test_claim_with_figure_not_in_evidence_is_rejected():
    chunk = _chunk("Revenue from operations was ₹ 2,40,893 crore in FY 2024-25.")
    check = EvidenceValidationService.check_claim
    assert check("Revenue was ₹2,40,893 crore in FY2024-25.", [chunk]).supported
    assert check("Revenue was 240893 crore.", [chunk]).supported  # comma-insensitive
    result = check("Revenue was ₹2,45,000 crore.", [chunk])
    assert not result.supported and "245000" in result.reason
    assert not check("Revenue grew.", []).supported


@pytest.fixture
def citation_service(tmp_path):
    reports = JSONReportRepository(str(tmp_path / "m"), str(tmp_path / "p"))
    companies = JSONCompanyRepository(str(tmp_path / "c.json"))
    companies.save(Company("A", "Alpha Infotech", "ALPHA"))
    reports.save(AnnualReport("A_FY2024-25", "A", "Alpha Annual Report", "FY2024-25", "a.pdf"))
    reports.save_pages("A_FY2024-25", [ReportPage("A_FY2024-25", i, f"page {i} text body") for i in (1, 2, 3)])
    return CitationService(reports, companies)


def test_citations_built_from_trusted_metadata(citation_service):
    result = citation_service.build(["E1", "E9"], {"E1": _chunk("Revenue text")})
    assert result.invalid_ids == ("E9",)  # invented id rejected
    citation = result.citations[0]
    assert (citation.company_name, citation.report_title, citation.pdf_page, citation.printed_page) == \
           ("Alpha Infotech", "Alpha Annual Report", 3, "1")
    assert citation.label() == "Alpha Infotech – Alpha Annual Report (FY2024-25), PDF p. 3 / printed p. 1"


def test_citation_rejected_when_page_or_report_missing(citation_service):
    ghost_page = DocumentChunk("x", "A_FY2024-25", "A", "FY2024-25", 99, None, "t")
    ghost_report = DocumentChunk("y", "Z_FY2024-25", "Z", "FY2024-25", 1, None, "t")
    result = citation_service.build(["E1", "E2"], {"E1": ghost_page, "E2": ghost_report})
    assert result.citations == () and result.invalid_ids == ("E1", "E2")


def test_llm_json_parsing():
    raw = "```json\n" + json.dumps({"status": "partial", "claims": [{"statement": "S", "evidence_ids": "E2"}],
                                    "not_found_parts": ["margin"]}) + "\n```"
    result = LLMAnswerGenerator.parse(raw)
    assert result.status == "partial" and result.claims[0].evidence_ids == ("E2",)
    assert result.not_found_parts == ("margin",)
    with pytest.raises(LLMProviderError):
        LLMAnswerGenerator.parse("Sure! Revenue was big.")


def test_gemini_without_key_is_unavailable_and_raises():
    provider = GeminiProvider(api_key="", model="gemini-test")
    assert not provider.is_available()
    with pytest.raises(LLMProviderError):
        provider.generate("hi")
