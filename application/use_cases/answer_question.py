"""Use case: answer a natural-language question from the selected annual reports."""
from __future__ import annotations

import logging

from application.dto.answer_dto import AnswerDTO
from application.services.rag_service import RAGService
from domain.entities.answer import Answer
from domain.entities.question import Question
from domain.exceptions.domain_exceptions import ITInsightError

logger = logging.getLogger(__name__)


class AnswerQuestionUseCase:

    def __init__(self, rag: RAGService) -> None:
        self._rag = rag

    @property
    def generator_name(self) -> str:
        return self._rag.active_generator_name

    def execute(self, text: str, company_ids: tuple[str, ...] = (),
                financial_years: tuple[str, ...] = ()) -> AnswerDTO:
        question = Question(text=text, company_ids=company_ids, financial_years=financial_years)
        try:
            answer = self._rag.answer(question)
        except ITInsightError as exc:  # e.g. embedding failure – never invent an answer
            logger.exception("Question answering failed")
            answer = Answer.not_found(question, notices=(f"The question could not be processed: {exc}",))
        return AnswerDTO.from_answer(answer)
