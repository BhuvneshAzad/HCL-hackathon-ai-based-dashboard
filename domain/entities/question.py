"""Question entity."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Question:
    """A user question plus optional scope filters.

    Empty ``company_ids`` / ``financial_years`` mean "all available".
    """

    text: str
    company_ids: tuple[str, ...] = field(default_factory=tuple)
    financial_years: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.text or not self.text.strip():
            raise ValueError("Question text must not be empty.")
