"""Port: chat LLM client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ChatResult:
    """A single chat completion plus its token accounting."""

    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


@runtime_checkable
class LLMClient(Protocol):
    """Generates a text completion from a system + user prompt."""

    model: str

    def complete(self, *, system: str, user: str) -> ChatResult:
        """Return a completion for the given prompt.

        Implementations must enforce timeouts and retries internally and raise
        :class:`app.errors.LLMError` on unrecoverable failure.
        """
        ...
