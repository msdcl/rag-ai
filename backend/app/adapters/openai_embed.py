"""OpenAI embeddings adapter implementing the :class:`Embedder` port.

Adds an on-disk cache keyed by ``(model, sha256(text))`` so re-indexing
unchanged schemas and repeating identical queries cost nothing. Embedding
token usage is tracked for cost accounting.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.errors import LLMError
from app.logging import get_logger

logger = get_logger(__name__)

_RETRYABLE = (APITimeoutError, APIConnectionError, RateLimitError)


class OpenAIEmbedder:
    """Batched, cached embedding client backed by the OpenAI API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        cache_dir: Path,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
    ) -> None:
        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        self.model = model
        self._max_retries = max_retries
        self._cache_dir = cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._consumed_tokens = 0

    @property
    def consumed_tokens(self) -> int:
        return self._consumed_tokens

    def _cache_key(self, text: str) -> str:
        digest = hashlib.sha256(f"{self.model}\x00{text}".encode()).hexdigest()
        return digest

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.json"

    def _read_cache(self, text: str) -> list[float] | None:
        path = self._cache_path(self._cache_key(text))
        if not path.exists():
            return None
        try:
            data: list[float] = json.loads(path.read_text())
            return data
        except (json.JSONDecodeError, OSError):
            return None

    def _write_cache(self, text: str, vector: list[float]) -> None:
        path = self._cache_path(self._cache_key(text))
        try:
            path.write_text(json.dumps(vector))
        except OSError as exc:  # caching is best-effort
            logger.warning("embedding_cache_write_failed", error=str(exc))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float] | None] = [self._read_cache(t) for t in texts]
        missing_idx = [i for i, vec in enumerate(results) if vec is None]
        if missing_idx:
            fresh = self._embed_remote([texts[i] for i in missing_idx])
            for slot, vector in zip(missing_idx, fresh):
                results[slot] = vector
                self._write_cache(texts[slot], vector)
        # All slots are populated at this point.
        return [vec for vec in results if vec is not None]

    def embed_query(self, text: str) -> list[float]:
        cached = self._read_cache(text)
        if cached is not None:
            return cached
        vector = self._embed_remote([text])[0]
        self._write_cache(text, vector)
        return vector

    def _embed_remote(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._embed_with_retry(texts)
        except _RETRYABLE as exc:
            logger.error("embedding_call_failed", error=str(exc), model=self.model)
            raise LLMError("The embedding service is temporarily unavailable.") from exc
        except Exception as exc:
            logger.error("embedding_call_error", error=str(exc), model=self.model)
            raise LLMError("Failed to generate embeddings.") from exc

    def _embed_with_retry(self, texts: list[str]) -> list[list[float]]:
        @retry(
            retry=retry_if_exception_type(_RETRYABLE),
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
            reraise=True,
        )
        def _call() -> list[list[float]]:
            response = self._client.embeddings.create(model=self.model, input=texts)
            if response.usage:
                with self._lock:
                    self._consumed_tokens += response.usage.total_tokens
            return [item.embedding for item in response.data]

        return _call()
