"""The single seam between JAIL and the outside world.

Everything network-facing lives behind :class:`ChatProvider` so the rest of the
pipeline stays testable — tests inject a fake and exercise the whole thing with no
network and no key.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable


class ChatRole(enum.Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True)
class ChatMessage:
    role: ChatRole
    content: str


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list[ChatMessage]
    response_schema: Optional[dict[str, Any]] = None
    temperature: float = 0.0


@dataclass(frozen=True)
class ChatCompletion:
    content: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None


@runtime_checkable
class ChatProvider(Protocol):
    """Complete a chat request, optionally constrained to a JSON Schema."""

    def complete(self, request: ChatRequest) -> ChatCompletion: ...


from .openrouter import OpenRouterProvider  # noqa: E402  (public re-export)

__all__ = [
    "ChatRole",
    "ChatMessage",
    "ChatRequest",
    "ChatCompletion",
    "ChatProvider",
    "OpenRouterProvider",
]
