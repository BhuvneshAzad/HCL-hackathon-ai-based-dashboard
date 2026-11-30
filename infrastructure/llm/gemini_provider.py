"""Google Gemini implementation of :class:`LLMProvider` (official ``google-genai`` SDK)."""
from __future__ import annotations

import logging

from domain.exceptions.domain_exceptions import LLMProviderError
from domain.interfaces.llm_provider import LLMProvider

logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    """Calls ``client.models.generate_content``. The model id comes from configuration."""

    def __init__(self, api_key: str | None, model: str, temperature: float = 0.0) -> None:
        self._api_key = api_key or ""
        self._model = model
        self._temperature = temperature
        self._client = None
        if self._api_key:
            from google import genai  # imported lazily so the app runs without the SDK
            self._client = genai.Client(api_key=self._api_key)

    @property
    def name(self) -> str:
        return f"gemini:{self._model}"

    def is_available(self) -> bool:
        return self._client is not None

    def generate(self, prompt: str, *, system_instruction: str | None = None,
                 json_output: bool = False) -> str:
        if self._client is None:
            raise LLMProviderError("Gemini is not configured (GEMINI_API_KEY missing).")
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self._temperature,
            response_mime_type="application/json" if json_output else None,
        )
        try:
            response = self._client.models.generate_content(
                model=self._model, contents=prompt, config=config)
        except Exception as exc:
            message = self._redact(str(exc))
            logger.error("Gemini call failed: %s", message)
            raise LLMProviderError(f"Gemini request failed: {message}") from None
        text = getattr(response, "text", None)
        if not text:
            raise LLMProviderError("Gemini returned an empty response (it may have been blocked).")
        return text

    def _redact(self, message: str) -> str:
        return message.replace(self._api_key, "***") if self._api_key else message
