"""The ``jail`` command — a thin shell over the library.

Exit codes: 0 ok · 1 drift/validation · 2 usage · 3 provider error.

Where the C# CLI resolves a type from an assembly, the Python CLI resolves a class from
an importable module: ``--type package.module:ClassName``.
"""

from __future__ import annotations

import argparse
import glob as globlib
import importlib
import json
import os
import sys
from typing import Optional

from . import locking
from .compiler import JailCompiler
from .locking import JailLock
from .options import CachePolicy, JailOptions
from .prompts import BuiltInTemplates, PromptContext
from .providers import OpenRouterProvider
from .result import JailBuildError
from .schema import generate_schema

_DEFAULT_MODEL = "anthropic/claude-sonnet-5"


def main(argv: Optional[list[str]] = None) -> int:
    # Templates and messages contain typographic dashes; keep them intact on consoles
    # whose default code page isn't UTF-8 (notably Windows).
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass

    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        _usage()
        return 2

    command, rest = argv[0], argv[1:]
    handlers = {
        "build": _build,
        "check": _check,
        "explain": _explain,
        "clean": _clean,
    }
    if command in ("-h", "--help", "help"):
        _usage()
        return 2
    handler = handlers.get(command)
    if handler is None:
        print(f"unknown command '{command}'", file=sys.stderr)
        _usage()
        return 2

    try:
        return handler(rest)
    except JailBuildError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1


# --- commands -------------------------------------------------------------


def _build(args: list[str]) -> int:
    ns = _parse(args, note=True)
    target = _resolve_type(ns.type)
    if target is None:
        return 2

    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or not key.strip():
        print("error: OPENROUTER_API_KEY is not set.", file=sys.stderr)
        return 3

    options = JailOptions(
        provider=OpenRouterProvider(key),
        model=ns.model or _DEFAULT_MODEL,
        template=BuiltInTemplates.by_id(ns.template or "default@1"),
        instructions=ns.note,
    )
    result = JailCompiler(options).build(target, ns.source)
    verb = "cache hit" if result.cache_hit else "generated"
    print(f"{verb} — {result.tokens_used} tokens → {JailCompiler.lock_path_for(ns.source)}")
    return 0


def _check(args: list[str]) -> int:
    ns = _parse(args)
    target = _resolve_type(ns.type)
    if target is None:
        return 2

    lock_path = JailCompiler.lock_path_for(ns.source)
    if not os.path.exists(lock_path):
        print(f"drift: no lockfile at '{lock_path}'.", file=sys.stderr)
        return 1

    expected = _fingerprint(target, ns.source, ns.template or "default@1", ns.model or _DEFAULT_MODEL)
    with open(lock_path, "r", encoding="utf-8") as fh:
        actual = JailLock.deserialize(fh.read()).fingerprint
    if expected != actual:
        print(f"drift: '{lock_path}' does not match current inputs. Regenerate.", file=sys.stderr)
        return 1
    print(f"ok: {lock_path} matches.")
    return 0


def _explain(args: list[str]) -> int:
    ns = _parse(args, note=True)
    target = _resolve_type(ns.type)
    if target is None:
        return 2

    template = BuiltInTemplates.by_id(ns.template or "default@1")
    schema = json.dumps(generate_schema(target), indent=2, ensure_ascii=False)
    with open(ns.source, "r", encoding="utf-8") as fh:
        source = fh.read()
    prompt = template.render(PromptContext(schema, source, _type_name(target), ns.note))
    print(prompt)
    return 0


def _clean(args: list[str]) -> int:
    pattern = next((a for a in args if not a.startswith("-")), "*.jail.lock")
    count = 0
    for path in globlib.glob(pattern):
        os.remove(path)
        count += 1
        print(f"deleted {path}")
    print(f"{count} lockfile(s) removed.")
    return 0


# --- helpers --------------------------------------------------------------


def _parse(args: list[str], note: bool = False) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="jail", add_help=False)
    p.add_argument("source")
    p.add_argument("--type", required=True)
    p.add_argument("--model")
    p.add_argument("--template")
    if note:
        p.add_argument("--note")
    else:
        p.set_defaults(note=None)
    return p.parse_args(args)


def _resolve_type(spec: str):
    """Resolve ``package.module:ClassName`` (or dotted ``package.module.ClassName``)."""
    if ":" in spec:
        module_name, _, attr = spec.partition(":")
    else:
        module_name, _, attr = spec.rpartition(".")
    if not module_name or not attr:
        print(f"error: --type '{spec}' must be 'module:ClassName'.", file=sys.stderr)
        return None
    # Make the current directory importable, like resolving a type from a local assembly.
    if "" not in sys.path:
        sys.path.insert(0, "")
    try:
        module = importlib.import_module(module_name)
    except ImportError as ex:
        print(f"error: could not import module '{module_name}': {ex}", file=sys.stderr)
        return None
    target = getattr(module, attr, None)
    if target is None:
        print(f"error: type '{attr}' not found in {module_name}.", file=sys.stderr)
        return None
    return target


def _fingerprint(target: type, source_path: str, template_id: str, model: str) -> str:
    schema_text = json.dumps(generate_schema(target), separators=(",", ":"), ensure_ascii=False)
    template = BuiltInTemplates.by_id(template_id)
    with open(source_path, "r", encoding="utf-8") as fh:
        source = fh.read()
    return locking.compute_fingerprint(
        locking.sha256(locking.canonicalize_source(source)),
        locking.sha256(schema_text),
        template_id,
        model,
        locking.canonical_provider_params(template.temperature),
    )


def _type_name(target: type) -> str:
    module = getattr(target, "__module__", "")
    qualname = getattr(target, "__qualname__", getattr(target, "__name__", str(target)))
    return f"{module}.{qualname}" if module and module != "builtins" else qualname


def _usage() -> None:
    print(
        """jail — Just AI, Lol

  jail build   <file.jail> --type <module:ClassName> [--model …] [--template …] [--note …]
  jail check   <file.jail> --type <module:ClassName> [--model …] [--template …]
  jail explain <file.jail> --type <module:ClassName> [--template …] [--note …]
  jail clean   [glob]

API key via OPENROUTER_API_KEY. See design-v1.md."""
    )


if __name__ == "__main__":
    raise SystemExit(main())
