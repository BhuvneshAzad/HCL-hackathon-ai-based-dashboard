"""Financial-year normalisation, unit parsing/conversion and entity invariants."""
import pytest

from domain.entities.answer import NOT_FOUND_MESSAGE, Answer, AnswerStatus
from domain.entities.document_chunk import DocumentChunk
from domain.entities.question import Question
from domain.exceptions.domain_exceptions import AmbiguousFinancialYearError, IncomparableUnitsError, UnknownUnitError
from domain.rules.financial_year import normalize_financial_year
from domain.rules.units import convert, parse_unit


@pytest.mark.parametrize("raw", ["FY2024-25", "2024-25", "FY 2024-25", "2024-2025", "FY25", "Fiscal 2025",
                                 "FY2025", "F.Y. 2024-25", "2024–25"])
def test_financial_year_variants_normalise(raw):
    assert normalize_financial_year(raw) == "FY2024-25"


@pytest.mark.parametrize("raw", ["", "2023-25", "next year", "FY"])
def test_ambiguous_financial_years_raise(raw):
    with pytest.raises(AmbiguousFinancialYearError):
        normalize_financial_year(raw)


@pytest.mark.parametrize("raw,canonical", [("₹ crore", "INR crore"), ("Rs. Crore", "INR crore"),
                                           ("INR million", "INR million"), ("US$ million", "USD million"),
                                           ("USD bn", "USD billion"), ("%", "%"), ("employees", "employees")])
def test_parse_unit(raw, canonical):
    assert parse_unit(raw).canonical == canonical


def test_unknown_unit_raises():
    with pytest.raises(UnknownUnitError):
        parse_unit("furlongs")


def test_convert_within_currency():
    assert convert(98_765, parse_unit("INR million"), parse_unit("INR crore")) == pytest.approx(9_876.5)
    assert convert(1, parse_unit("USD billion"), parse_unit("USD million")) == pytest.approx(1000)


def test_never_convert_across_currencies_or_kinds():
    with pytest.raises(IncomparableUnitsError):
        convert(1, parse_unit("USD million"), parse_unit("INR crore"))
    with pytest.raises(IncomparableUnitsError):
        convert(1, parse_unit("%"), parse_unit("INR crore"))


def test_factual_answer_requires_citation():
    with pytest.raises(ValueError):
        Answer(question=Question("q"), text="Revenue was 10.", status=AnswerStatus.ANSWERED)


def test_not_found_answer_uses_exact_text():
    answer = Answer.not_found(Question("q"))
    assert answer.text == NOT_FOUND_MESSAGE == "Not found in the provided annual reports."


def test_empty_question_rejected():
    with pytest.raises(ValueError):
        Question("   ")


def test_chunk_id_is_stable():
    assert DocumentChunk.make_id("TCS_FY2024-25", 12, 3) == "TCS_FY2024-25:p0012:c03"
