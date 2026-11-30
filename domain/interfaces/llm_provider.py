"""Port: large language model text generation."""
from __future__ import annotations

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """A stateless text generator.

    Implementations must raise
    :class:`~domain.exceptions.domain_exceptions.LLMProviderError` on any failure and must
    never log or expose API keys.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider/model identifier shown to users (e.g. ``gemini:gemini-2.5-flash``)."""

    @abstractmethod
    def is_available(self) -> bool:
        """True if the provider is configured (e.g. API key present)."""

    @abstractmethod
    def generate(self, prompt: str, *, system_instruction: str | None = None,
                 json_output: bool = False) -> str:
        """Generate a completion. With ``json_output=True`` the result must be a JSON string."""
