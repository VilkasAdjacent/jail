"""Reflect a Python type into a JSON Schema (draft 2020-12).

Where the C# reference reflects a CLR type and honors ``System.Text.Json`` attributes,
this reflects a :func:`dataclasses.dataclass` and honors field ``metadata`` plus the
standard typing constructs. The schema is what grounds the model; deserialization back
into the dataclass is what validates the result — one source of truth for both.

Recognized field ``metadata`` keys (the Pythonic analog of the STJ attributes):

* ``json_name``   → the property key (like ``[JsonPropertyName]``)
* ``description`` → a ``"description"`` hint for the model (like ``[Description]``)
* ``ignore``      → omit the property from the schema (like ``[JsonIgnore]``)

v1 scope: dataclasses, primitives, enums, Optional, lists, and dicts — the 90% that
makes demos work. Unknown types are treated as ``string`` (the documented escape hatch).
"""

from __future__ import annotations

import dataclasses
import datetime
import enum
import types
import typing
import uuid
from typing import Any, Callable, Optional

NamingPolicy = Callable[[str], str]

_UNION_TYPES = (typing.Union, types.UnionType)


def generate_schema(tp: type, naming_policy: Optional[NamingPolicy] = None) -> dict[str, Any]:
    """Reflect ``tp`` into a JSON Schema object. ``$schema`` is appended last to match
    the reference implementation's key ordering."""
    schema = _build_node(tp, naming_policy, set())
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return schema


def _unwrap_optional(tp: Any) -> tuple[Any, bool]:
    """Peel an ``Optional[X]`` / ``X | None`` down to ``X``, reporting nullability."""
    origin = typing.get_origin(tp)
    if origin in _UNION_TYPES:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if len(args) == 1:
            return args[0], True
        # Multiple non-None arms: not something we model precisely; treat as string.
        return args[0] if args else str, True
    return tp, False


def _build_node(tp: Any, naming: Optional[NamingPolicy], visiting: set) -> dict[str, Any]:
    tp, _ = _unwrap_optional(tp)

    if tp is str:
        return {"type": "string"}
    if tp is bool:
        return {"type": "boolean"}
    if tp is int:
        return {"type": "integer"}
    if tp is float:
        return {"type": "number"}
    if tp in (datetime.datetime, datetime.date, uuid.UUID):
        return {"type": "string"}

    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        return {"type": "string", "enum": [m.name for m in tp]}

    value_type = _dict_value_type(tp)
    if value_type is not None:
        return {
            "type": "object",
            "additionalProperties": _build_node(value_type, naming, visiting),
        }

    element_type = _sequence_element_type(tp)
    if element_type is not None:
        return {
            "type": "array",
            "items": _build_node(element_type, naming, visiting),
        }

    if dataclasses.is_dataclass(tp):
        return _build_object(tp, naming, visiting)

    # Escape hatch: anything we don't recognize is treated as a string.
    return {"type": "string"}


def _build_object(tp: type, naming: Optional[NamingPolicy], visiting: set) -> dict[str, Any]:
    # Break reference cycles conservatively.
    if tp in visiting:
        return {"type": "object"}
    visiting.add(tp)

    hints = typing.get_type_hints(tp)
    properties: dict[str, Any] = {}
    required: list[str] = []

    for f in dataclasses.fields(tp):
        if f.metadata.get("ignore"):
            continue

        field_type = hints.get(f.name, f.type)
        name = _resolve_name(f, naming)
        node = _build_node(field_type, naming, visiting)

        description = f.metadata.get("description")
        if description is not None:
            node["description"] = description

        properties[name] = node
        if _is_required(f, field_type):
            required.append(name)

    visiting.discard(tp)

    obj: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
    }
    if required:
        obj["required"] = required
    return obj


def _resolve_name(f: dataclasses.Field, naming: Optional[NamingPolicy]) -> str:
    explicit = f.metadata.get("json_name")
    if explicit is not None:
        return explicit
    return naming(f.name) if naming else f.name


def _is_required(f: dataclasses.Field, field_type: Any) -> bool:
    """A field is required unless it is ``Optional`` or carries a default. This is the
    Pythonic analog of the reference rule (see python/README.md for the portability note
    on why the ``required`` set can differ from the C# implementation)."""
    if f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
        return False
    _, optional = _unwrap_optional(field_type)
    return not optional


def _dict_value_type(tp: Any) -> Optional[Any]:
    origin = typing.get_origin(tp)
    if origin in (dict, typing.Dict) or (
        isinstance(origin, type) and issubclass(origin, dict)
    ):
        args = typing.get_args(tp)
        return args[1] if len(args) == 2 else str
    return None


def _sequence_element_type(tp: Any) -> Optional[Any]:
    if tp is str or tp is bytes:
        return None
    origin = typing.get_origin(tp)
    if origin in (list, set, frozenset, tuple, typing.List, typing.Sequence):
        args = typing.get_args(tp)
        if not args:
            return str
        # For homogeneous tuples like tuple[int, ...] and the common list[X] case.
        return args[0]
    return None
