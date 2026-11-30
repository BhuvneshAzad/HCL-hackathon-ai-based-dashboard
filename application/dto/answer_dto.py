"""Data transfer objects for question answering."""
from __future__ import annotations

from dataclasses import dataclass, field

from domain.entities.answer import Answer


@dataclass(frozen=True)
class CitationDTO:
    number: int
    label: str
    company_name: str
    report_title: str
    financial_year: str
    pdf_page: int
    printed_page: str | None
    excerpt: str
    chunk_id: str


@dataclass(frozen=True)
class AnswerDTO:
    question: str
    text: str
    status: str
    citations: tuple[CitationDTO, ...]
    unsupported_parts: tuple[str, ...] = field(default_factory=tuple)
    notices: tuple[str, ...] = field(default_factory=tuple)
    provider: str = ""

    @classmethod
    def from_answer(cls, answer: Answer) -> "AnswerDTO":
        return cls(
            question=answer.question.text, text=answer.text, status=answer.status.value,
            citations=tuple(CitationDTO(number=i, label=c.label(), company_name=c.company_name,
                                        report_title=c.report_title, financial_year=c.financial_year,
                                        pdf_page=c.pdf_page, printed_page=c.printed_page,
                                        excerpt=c.excerpt, chunk_id=c.chunk_id)
                            for i, c in enumerate(answer.citations, start=1)),
            unsupported_parts=answer.unsupported_parts, notices=answer.notices,
            provider=answer.provider)
