"""The seven-step pipeline: load source, reflect a schema, render the prompt, check the
lock, generate on a miss, validate, and pin the result.

Never touches the network directly — all model calls go through ``options.provider``.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional, TypeVar

from . import locking
from .locking import JailLock, LockInputs
from .materialize import materialize
from .options import CachePolicy, JailOptions
from .prompts import PromptContext
from .providers import ChatMessage, ChatRequest, ChatRole
from .result import JailBuildError, JailResult, JailValidationError
from .schema import generate_schema

T = TypeVar("T")


class JailCompiler:
    def __init__(self, options: Optional[JailOptions] = None) -> None:
        self.options = options or JailOptions()

    @staticmethod
    def lock_path_for(source_path: str) -> str:
        return source_path + ".lock"

    def build(self, target: type, source_path: str) -> JailResult:
        with open(source_path, "r", encoding="utf-8") as fh:
            source = fh.read()
        return self.build_from_source(target, source, self.lock_path_for(source_path))

    def build_from_source(self, target: type, source: str, lock_path: str) -> JailResult:
        options = self.options

        # 2. Reflect the schema.
        schema = generate_schema(target, options.naming_policy)
        schema_text = _compact_json(schema)

        # Fingerprint everything that can change the output.
        source_hash = locking.sha256(locking.canonicalize_source(source))
        schema_hash = locking.sha256(schema_text)
        params_canonical = locking.canonical_provider_params(options.template.temperature)
        fingerprint = locking.compute_fingerprint(
            source_hash, schema_hash, options.template.id, options.model, params_canonical
        )

        # 4. Cache check.
        existing = _try_read_lock(lock_path)
        lock_matches = existing is not None and existing.fingerprint == fingerprint

        if options.cache_policy is not CachePolicy.REGENERATE and lock_matches:
            assert existing is not None
            return JailResult(
                value=materialize(existing.output, target),
                cache_hit=True,
                lock=existing,
                tokens_used=0,
            )

        if options.cache_policy is CachePolicy.FROZEN:
            raise JailBuildError(
                f"Frozen build: no lockfile at '{lock_path}'. Run `jail build` and commit the lock."
                if existing is None
                else f"Frozen build: '{lock_path}' is stale (inputs changed). Regenerate and commit the lock."
            )

        # 5. Generate. Requires a provider.
        if options.provider is None:
            raise JailBuildError(
                "No ChatProvider configured; cannot generate. Set JailOptions.provider."
            )

        prompt = options.template.render(
            PromptContext(schema_text, source, _type_name(target), options.instructions)
        )
        request = ChatRequest(
            model=options.model,
            messages=[ChatMessage(ChatRole.SYSTEM, prompt)],
            response_schema=schema,
            temperature=options.template.temperature,
        )

        tokens = 0
        last_error: Optional[Exception] = None

        for _ in range(max(1, options.max_attempts)):
            completion = options.provider.complete(request)
            tokens += (completion.prompt_tokens or 0) + (completion.completion_tokens or 0)
            try:
                # 6. Validate by materializing into the target type.
                raw = _strip_fences(completion.content)
                try:
                    parsed = json.loads(raw) if raw else None
                except json.JSONDecodeError as ex:
                    raise JailValidationError(f"Model returned invalid JSON: {ex}") from ex
                if parsed is None:
                    raise JailValidationError("Model returned empty/invalid JSON.")

                value = materialize(parsed, target)

                # 7. Pin the result.
                provider_params = {"temperature": locking._normalize_number(options.template.temperature)}
                lock = JailLock(
                    generated=locking.utc_now_iso(),
                    fingerprint=fingerprint,
                    target_type=_type_name(target),
                    output=parsed,
                    inputs=LockInputs(
                        source_hash=source_hash,
                        schema_hash=schema_hash,
                        template_id=options.template.id,
                        model=options.model,
                        provider_params=provider_params,
                    ),
                )
                with open(lock_path, "w", encoding="utf-8") as fh:
                    fh.write(lock.serialize())
                return JailResult(value=value, cache_hit=False, lock=lock, tokens_used=tokens)
            except JailValidationError as ex:
                last_error = ex

        raise JailBuildError(
            f"Model failed to produce schema-valid JSON after {options.max_attempts} attempt(s): "
            f"{last_error}"
        )


def _try_read_lock(lock_path: str) -> Optional[JailLock]:
    if not os.path.exists(lock_path):
        return None
    with open(lock_path, "r", encoding="utf-8") as fh:
        return JailLock.deserialize(fh.read())


def _type_name(target: type) -> str:
    module = getattr(target, "__module__", "")
    qualname = getattr(target, "__qualname__", getattr(target, "__name__", str(target)))
    return f"{module}.{qualname}" if module and module != "builtins" else qualname


def _compact_json(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _strip_fences(s: str) -> str:
    """Defensive: strip ```json fences if a model ignores the "no fences" rule."""
    s = s.strip()
    if not s.startswith("```"):
        return s
    newline = s.find("\n")
    if newline < 0:
        return s
    s = s[newline + 1 :]
    last_fence = s.rfind("```")
    return (s[:last_fence] if last_fence >= 0 else s).strip()
