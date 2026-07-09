"""OpenAI chat adapter implementing the :class:`LLMClient` port.

Wraps the OpenAI SDK with:
  * a hard request timeout,
  * exponential-backoff retries (``tenacity``) on transient errors, and
  * token-usage capture for cost accounting.
"""

from __future__ import annotations

from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.errors import LLMError
from app.logging import get_logger
from app.ports.llm import ChatResult

logger = get_logger(__name__)

_RETRYABLE = (APITimeoutError, APIConnectionError, RateLimitError)


class OpenAIChatClient:
    """Chat completion client backed by the OpenAI API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
    ) -> None:
        # We manage retries ourselves via tenacity for explicit backoff/logging.
        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        self.model = model
        self._max_retries = max_retries

    def complete(
        self, *, system: str, user: str, temperature: float = 0.0, model: str | None = None
    ) -> ChatResult:
        try:
            return self._complete_with_retry(
                system=system, user=user, temperature=temperature, model=model or self.model
            )
        except _RETRYABLE as exc:
            logger.error("llm_call_failed", error=str(exc), model=model or self.model)
            raise LLMError("The language model is temporarily unavailable.") from exc
        except Exception as exc:
            logger.error("llm_call_error", error=str(exc), model=model or self.model)
            raise LLMError("Failed to generate a response from the language model.") from exc

    def _complete_with_retry(
        self, *, system: str, user: str, temperature: float, model: str
    ) -> ChatResult:
        # Build the retrying callable lazily so max_retries is configurable.
        @retry(
            retry=retry_if_exception_type(_RETRYABLE),
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
            reraise=True,
        )
        def _call() -> ChatResult:
            response = self._client.chat.completions.create(
                model=model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            text = (response.choices[0].message.content or "").strip()
            usage = response.usage
            return ChatResult(
                text=text,
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
            )

        return _call()
