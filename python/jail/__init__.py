"""JAIL — Just AI, Lol. A config format with no syntax (Python port).

You write the config you want in plain English. At build time a language model is
handed the *actual target type* — reflected into a JSON Schema — and made to emit JSON
that materializes into it. The result is pinned in a lockfile, so builds are
deterministic and CI never rolls dice.

    from dataclasses import dataclass
    import jail

    @dataclass
    class ServerConfig:
        service_name: str
        port: int
        ...

    cfg = jail.load(ServerConfig, "server.jail")
"""

from __future__ import annotations

from typing import Optional, TypeVar

from .compiler import JailCompiler
from .locking import (
    JailLock,
    LockInputs,
    canonicalize_source,
    compute_fingerprint,
    sha256,
)
from .options import CachePolicy, JailOptions
from .prompts import BuiltInTemplates, PromptContext, PromptTemplate
from .providers import (
    ChatCompletion,
    ChatMessage,
    ChatProvider,
    ChatRequest,
    ChatRole,
    OpenRouterProvider,
)
from .result import JailBuildError, JailResult, JailValidationError
from .schema import generate_schema

T = TypeVar("T")

__all__ = [
    "load",
    "build",
    "Jail",
    "JailCompiler",
    "JailOptions",
    "CachePolicy",
    "JailResult",
    "JailBuildError",
    "JailValidationError",
    "JailLock",
    "LockInputs",
    "PromptTemplate",
    "PromptContext",
    "BuiltInTemplates",
    "ChatProvider",
    "ChatRole",
    "ChatMessage",
    "ChatRequest",
    "ChatCompletion",
    "OpenRouterProvider",
    "generate_schema",
    "sha256",
    "canonicalize_source",
    "compute_fingerprint",
]


def load(target: type, source_path: str, options: Optional[JailOptions] = None):
    """Read source + lock, generate if needed, and return the typed object."""
    return build(target, source_path, options).value


def build(target: type, source_path: str, options: Optional[JailOptions] = None) -> JailResult:
    """Like :func:`load` but returns the full :class:`JailResult` with build metadata."""
    return JailCompiler(options or JailOptions()).build(target, source_path)


class Jail:
    """Static convenience facade, mirroring the reference implementation's shape."""

    @staticmethod
    def load(target: type, source_path: str, options: Optional[JailOptions] = None):
        return load(target, source_path, options)

    @staticmethod
    def build(target: type, source_path: str, options: Optional[JailOptions] = None) -> JailResult:
        return build(target, source_path, options)
