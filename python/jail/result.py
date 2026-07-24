"""The outcome of a build, and the errors a build can raise."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from .locking import JailLock

T = TypeVar("T")


@dataclass(frozen=True)
class JailResult(Generic[T]):
    """The outcome of a build: the typed value plus metadata about how it was produced."""

    value: T
    cache_hit: bool
    lock: JailLock
    tokens_used: int


class JailBuildError(Exception):
    """Raised when the model's JSON never validates against the schema, or when a
    :class:`~jail.options.CachePolicy` ``FROZEN`` build finds drift or a missing lock."""


class JailValidationError(JailBuildError):
    """The model returned JSON that does not materialize into the target type. Caught
    inside the retry loop so a bad completion is retried rather than fatal."""
