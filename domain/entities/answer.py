"""Answer entity and the mandated not-found response."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from domain.entities.citation import Citation
from domain.entities.question import Question

NOT_FOUND_MESSAGE = "Not found in the provided annual reports."


class AnswerStatus(str, Enum):
    ANSWERED = "answered"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"
    DECLINED = "declined"  # forecasts / investment advice – text is still NOT_FOUND_MESSAGE


@dataclass(frozen=True)
class Answer:
    """A grounded answer. ``text`` is either built from validated claims or is
    exactly :data:`NOT_FOUND_MESSAGE`."""

    question: Question
    text: str
    status: AnswerStatus
    citations: tuple[Citation, ...] = field(default_factory=tuple)
    unsupported_parts: tuple[str, ...] = field(default_factory=tuple)
    provider: str = ""
    notices: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def not_found(cls, question: Question, *, declined: bool = False, provider: str = "",
                  notices: tuple[str, ...] = ()) -> "Answer":
        return cls(question=question, text=NOT_FOUND_MESSAGE,
                   status=AnswerStatus.DECLINED if declined else AnswerStatus.NOT_FOUND,
                   provider=provider, notices=notices)

    def __post_init__(self) -> None:
        if self.status in (AnswerStatus.ANSWERED, AnswerStatus.PARTIAL) and not self.citations:
            raise ValueError("A factual answer must carry at least one citation.")
