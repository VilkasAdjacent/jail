"""Build options: model, provider, template, cache policy."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional

from .prompts import BuiltInTemplates, PromptTemplate
from .providers import ChatProvider
from .schema import NamingPolicy


class CachePolicy(enum.Enum):
    #: Use the lock when the fingerprint matches; regenerate on drift. (default)
    PREFER_LOCK = "prefer_lock"
    #: Use the lock when it matches; ERROR on drift or a missing lock. Use in CI.
    FROZEN = "frozen"
    #: Ignore the lock, always call the model, rewrite the lock.
    REGENERATE = "regenerate"


@dataclass
class JailOptions:
    #: The one seam to the outside world. Required to actually generate.
    provider: Optional[ChatProvider] = None

    model: str = "anthropic/claude-sonnet-5"

    template: PromptTemplate = field(default_factory=lambda: BuiltInTemplates.Default)

    #: Extra per-call instructions injected into the template.
    instructions: Optional[str] = None

    cache_policy: CachePolicy = CachePolicy.PREFER_LOCK

    #: Naming policy applied when reflecting field names (matches your serializer).
    naming_policy: Optional[NamingPolicy] = None

    #: Attempts to get schema-valid JSON before failing.
    max_attempts: int = 2
