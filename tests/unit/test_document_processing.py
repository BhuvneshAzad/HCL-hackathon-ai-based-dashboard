"""PDF extraction, normalisation, printed-page detection and chunking."""
import pytest

from application.services.document_processing_service import Chunker, PrintedPageDetector, TextNormalizer
from domain.entities.annual_report import AnnualReport
from domain.entities.report_page import ReportPage
from domain.exceptions.domain_exceptions import InvalidDocumentError
from infrastructure.extraction.pymupdf_extractor import PyMuPDFExtractor
from tests.conftest import make_pdf


def test_extractor_preserves_one_based_pages(tmp_path):
    pdf = make_pdf(tmp_path / "r.pdf", ["Cover page text here", "Second page body text", ""])
    pages = PyMuPDFExtractor().extract_pages(str(pdf), "R1")
    assert [p.pdf_page for p in pages] == [1, 2, 3]
    assert "Second page body" in pages[1].text
    assert pages[2].is_empty  # empty pages are kept, not dropped


def test_extractor_rejects_missing_and_non_pdf(tmp_path):
    with pytest.raises(InvalidDocumentError):
        PyMuPDFExtractor().validate(str(tmp_path / "missing.pdf"))
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    with pytest.raises(InvalidDocumentError):
        PyMuPDFExtractor().validate(str(bad))
    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4 garbage")
    with pytest.raises(InvalidDocumentError):
        PyMuPDFExtractor().validate(str(corrupt))


def test_normalizer_keeps_numbers_and_fixes_whitespace():
    text = "Revenue was  ₹ 2,40,893   crore\n\n\n\nmanage-\nment"
    assert TextNormalizer().normalize(text) == "Revenue was ₹ 2,40,893 crore\n\nmanagement"


def test_printed_page_detection_uses_consistent_offset():
    pages = [ReportPage("R", i, f"Body text for page {i} with enough words\n{i - 2}") for i in range(3, 9)]
    pages.append(ReportPage("R", 9, "Revenue table\n2024\n999"))  # stray numbers, wrong offset
    detected = PrintedPageDetector().detect(pages)
    assert [p.printed_page for p in detected[:6]] == ["1", "2", "3", "4", "5", "6"]
    assert detected[6].printed_page is None
    assert not detected[0].text.endswith("1")  # label line removed from body


def test_printed_page_not_guessed_without_support():
    pages = [ReportPage("R", 1, "Only one page\n7")]
    assert PrintedPageDetector().detect(pages)[0].printed_page is None


def test_chunker_keeps_metadata_and_never_crosses_pages():
    report = AnnualReport("R1", "ALPHA", "AR", "FY2024-25", "x.pdf")
    long_text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(8))
    pages = [ReportPage("R1", 1, long_text, "1"), ReportPage("R1", 2, "Short second page text body.", "2"),
             ReportPage("R1", 3, "")]
    chunks = Chunker(chunk_size=500, overlap=80).chunk_pages(report, pages)
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(len(c.text) <= 500 for c in chunks)
    assert {c.pdf_page for c in chunks} == {1, 2}
    assert all(c.company_id == "ALPHA" and c.financial_year == "FY2024-25" for c in chunks)
    page2 = [c for c in chunks if c.pdf_page == 2]
    assert len(page2) == 1 and page2[0].printed_page == "2" and "Paragraph" not in page2[0].text


def test_chunker_rejects_bad_overlap():
    with pytest.raises(ValueError):
        Chunker(chunk_size=100, overlap=100)
