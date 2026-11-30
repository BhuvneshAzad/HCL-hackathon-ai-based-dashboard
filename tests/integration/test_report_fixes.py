"""Regression tests for problems found with the real FY2025-26 reports (synthetic data only)."""
import json

import fitz
import pytest

from application.services.answer_generators import EvidenceItem, ExtractiveAnswerGenerator
from application.services.evidence_validation_service import EvidenceValidationService
from application.services.retrieval_service import RetrievalService
from application.services.text_utils import content_phrases, phrase_coverage
from domain.entities.document_chunk import DocumentChunk, ScoredChunk
from infrastructure.extraction.pymupdf_extractor import PyMuPDFExtractor
from tests.conftest import FakeLLM


def _chunk(text, chunk_id="c1"):
    return DocumentChunk(chunk_id, "A_FY2025-26", "A", "FY2025-26", 3, None, text)


# --------------------------------------------------------------------------- claim checking
@pytest.mark.parametrize("label", ["FY2025-26", "FY 2025-26", "2025-26", "FY26", "2025–26"])
def test_report_year_label_is_not_treated_as_a_figure(label):
    assert EvidenceValidationService.check_claim(
        f"In {label}, the company launched AI Labs.", [_chunk("The company launched AI Labs.")]).supported


@pytest.mark.parametrize("statement", [
    "In FY2025-26, margin was 26%.",            # figure equal to the year suffix
    "In FY2025-26, 26 AI labs were launched.",
    "In FY2024-25, AI Labs were launched.",     # not the cited report's year
    "Revenue grew 2025-26% on AI Labs.",
])
def test_year_labels_do_not_hide_unsupported_figures(statement):
    assert not EvidenceValidationService.check_claim(
        statement, [_chunk("The company launched AI Labs.")]).supported


# --------------------------------------------------------------------------- retrieval
def test_exact_phrase_outranks_scattered_words():
    phrases = content_phrases("What was Infosys operating margin?", {"infosys"})
    assert phrases == ["operating margin"]
    assert phrase_coverage(phrases, "Operating\nmargin (%) 21.9 22.6") == 1.0
    assert phrase_coverage(phrases, "operating cash flow and gross margin") == 0.0
    service = RetrievalService(None, None, None)
    ranked = service._rerank([ScoredChunk(_chunk("operating cash flow and gross margin", "scattered"), 0.60),
                              ScoredChunk(_chunk("Operating margin (%) 20.3", "exact"), 0.55)],
                             ["operating", "margin"], phrases)
    assert ranked[0].chunk.chunk_id == "exact"


# --------------------------------------------------------------------------- keyword fallback
def test_fallback_refuses_figures_for_unknown_company():
    evidence = [EvidenceItem("E1", _chunk("We grew partner revenue by 12% with Google Cloud this year."), "A")]
    generator = ExtractiveAnswerGenerator()
    assert generator.generate("What was Google's revenue?", evidence, {"alpha"}).status == "not_found"
    assert generator.generate("What was Alpha revenue growth?", evidence, {"alpha"}).status == "answered"


# --------------------------------------------------------------------------- PDF text
def test_rotated_table_is_read_row_by_row(tmp_path):
    path = tmp_path / "rotated.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.set_rotation(90)
        for y, row in ((100, "Permanent employees 13.2 11.6 12.6"), (130, "Second row 1.1 2.2 3.3")):
            page.insert_text(fitz.Point(80, y) * page.derotation_matrix, row, fontsize=11, rotate=90)
        doc.save(path)
    text = PyMuPDFExtractor().extract_pages(str(path), "R")[0].text
    assert "Permanent employees 13.2 11.6 12.6" in text and "Second row 1.1 2.2 3.3" in text


def test_only_rupee_font_glyphs_become_the_rupee_sign(tmp_path):
    path = tmp_path / "rupee.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "H", fontname="hebo")
        page.insert_text((72, 120), "HCL Headcount", fontname="helv")
        for font in page.get_fonts():
            if font[3] == "Helvetica-Bold":  # stands in for the legacy rupee font
                doc.xref_set_key(font[0], "BaseFont", "/ABCDEF+ITFRupee")
        assert any("ITFRupee" in font[3] for font in page.get_fonts())
        doc.save(path)
    text = PyMuPDFExtractor().extract_pages(str(path), "R")[0].text
    assert "₹" in text and "HCL Headcount" in text


# --------------------------------------------------------------------------- verified figures in answers
def _load_margin(container, tmp_path):
    path = tmp_path / "curated.json"
    path.write_text(json.dumps([{
        "report_id": "ALPHA_FY2024-25", "metric_key": "operating_margin", "value": "24.6", "unit": "%",
        "financial_year": "FY 2024-25", "basis": "consolidated", "pdf_page": 2,
        "source_text": "Operating margin stood at 24.6% for the year."}]), encoding="utf-8")
    assert container.extract_metrics.load_curated(str(path)).validated == 1


def test_verified_figure_is_used_with_a_verbatim_citation(ingested, tmp_path):
    container = ingested()
    _load_margin(container, tmp_path)
    answer = container.answer_question.execute("What was Alpha operating margin in FY2024-25?")
    assert "Alpha Infotech: Operating margin was 24.6% (FY2024-25, consolidated)." in answer.text
    assert answer.citations[0].pdf_page == 2
    assert answer.citations[0].excerpt == "Operating margin stood at 24.6% for the year."


def test_verified_fact_reaches_llm_but_wrong_figures_are_still_removed(ingested, tmp_path):
    llm = FakeLLM(lambda prompt: json.dumps({"status": "answered", "claims": [
        {"statement": "Alpha's operating margin was 24.6% in FY2024-25.", "evidence_ids": ["E1"]},
        {"statement": "Alpha's operating margin was 31.2% in FY2024-25.", "evidence_ids": ["E1"]}]}))
    container = ingested(llm)
    _load_margin(container, tmp_path)
    answer = container.answer_question.execute("What was Alpha operating margin?")
    assert "VERIFIED FACTS" in llm.prompts[0]
    assert "24.6%" in answer.text and "31.2%" not in answer.text


@pytest.mark.parametrize("question", ["What was Google's operating margin?", "What was Beta operating margin?",
                                      "What was Alpha operating margin in FY2023-24?"])
def test_verified_figure_is_never_used_for_another_company_or_year(ingested, tmp_path, question):
    container = ingested()
    _load_margin(container, tmp_path)
    assert "24.6" not in container.answer_question.execute(question).text


# --------------------------------------------------------------------------- metrics
def test_llm_extraction_never_replaces_curated_value(ingested, tmp_path):
    def responder(prompt):
        return json.dumps({"metrics": [
            {"value": "24.6", "unit": "%", "financial_year": "FY 2024-25", "basis": basis, "pdf_page": 2,
             "source_text": "Operating margin stood at 24.6% for the year.", "dimension": dimension}
            for basis, dimension in (("consolidated", None), ("standalone", "Other name"))]})
    container = ingested(FakeLLM(responder))
    path = tmp_path / "curated.json"
    path.write_text(json.dumps([{
        "report_id": "ALPHA_FY2024-25", "metric_key": "operating_margin", "value": "24.6", "unit": "%",
        "financial_year": "FY 2024-25", "basis": "not_applicable", "pdf_page": 2,
        "source_text": "Operating margin stood at 24.6%"}]), encoding="utf-8")
    assert container.extract_metrics.load_curated(str(path)).validated == 1
    before = container.extract_metrics.list_metrics()
    summary = container.extract_metrics.extract_with_llm("ALPHA_FY2024-25", ["operating_margin"])
    assert container.extract_metrics.list_metrics() == before
    assert summary.validated == 0 and any("kept the curated" in m for m in summary.messages)
