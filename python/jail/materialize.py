"""Materialize parsed JSON into the target type.

Materializing *is* the validation: if the model's JSON doesn't fit the dataclass —
missing a required field, wrong primitive type, an unknown enum member — this raises
:class:`JailValidationError`, which the compiler's retry loop catches. Unknown keys are
ignored (lenient, like a typical deserializer); the schema's ``additionalProperties:
false`` is what the model is constrained by up front.
"""

from __future__ import annotations

import dataclasses
import datetime
import enum
import types
import typing
import uuid
from typing import Any, Optional

from .result import JailValidationError

_UNION_TYPES = (typing.Union, types.UnionType)


def materialize(node: Any, tp: Any) -> Any:
    inner, optional = _unwrap_optional(tp)
    if node is None:
        if optional:
            return None
        raise JailValidationError(f"Expected {_name(tp)}, got null.")
    tp = inner

    if tp is Any or tp is object:
        return node

    if tp is str:
        return _expect(node, str, "string")
    if tp is bool:
        return _expect(node, bool, "boolean")
    if tp is int:
        if isinstance(node, bool) or not isinstance(node, int):
            raise JailValidationError(f"Expected integer, got {_kind(node)}.")
        return node
    if tp is float:
        if isinstance(node, bool) or not isinstance(node, (int, float)):
            raise JailValidationError(f"Expected number, got {_kind(node)}.")
        return float(node)

    if tp is datetime.datetime:
        return _parse(node, datetime.datetime.fromisoformat, "datetime")
    if tp is datetime.date:
        return _parse(node, datetime.date.fromisoformat, "date")
    if tp is uuid.UUID:
        return _parse(node, uuid.UUID, "uuid")

    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        if not isinstance(node, str):
            raise JailValidationError(f"Expected enum name for {tp.__name__}, got {_kind(node)}.")
        try:
            return tp[node]  # lookup by member name, matching the schema's enum values
        except KeyError:
            raise JailValidationError(f"'{node}' is not a member of {tp.__name__}.") from None

    value_type = _dict_value_type(tp)
    if value_type is not None:
        if not isinstance(node, dict):
            raise JailValidationError(f"Expected object, got {_kind(node)}.")
        return {k: materialize(v, value_type) for k, v in node.items()}

    element_type = _sequence_element_type(tp)
    if element_type is not None:
        if not isinstance(node, list):
            raise JailValidationError(f"Expected array, got {_kind(node)}.")
        return [materialize(item, element_type) for item in node]

    if dataclasses.is_dataclass(tp):
        return _materialize_object(node, tp)

    # Unknown type (escape hatch: schema treated it as string) — pass the value through.
    return node


def _materialize_object(node: Any, tp: type) -> Any:
    if not isinstance(node, dict):
        raise JailValidationError(f"Expected object for {tp.__name__}, got {_kind(node)}.")

    hints = typing.get_type_hints(tp)
    kwargs: dict[str, Any] = {}

    for f in dataclasses.fields(tp):
        if f.metadata.get("ignore"):
            continue
        name = f.metadata.get("json_name", f.name)
        field_type = hints.get(f.name, f.type)

        if name in node:
            kwargs[f.name] = materialize(node[name], field_type)
            continue

        if f.default is not dataclasses.MISSING:
            continue  # dataclass supplies the default
        if f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
            continue
        _, optional = _unwrap_optional(field_type)
        if optional:
            kwargs[f.name] = None
            continue
        raise JailValidationError(f"Missing required field '{name}' for {tp.__name__}.")

    return tp(**kwargs)


def _unwrap_optional(tp: Any) -> tuple[Any, bool]:
    origin = typing.get_origin(tp)
    if origin in _UNION_TYPES:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if len(args) == 1:
            return args[0], True
        return (args[0] if args else str), True
    return tp, False


def _dict_value_type(tp: Any) -> Optional[Any]:
    origin = typing.get_origin(tp)
    if origin in (dict, typing.Dict) or (isinstance(origin, type) and issubclass(origin, dict)):
        args = typing.get_args(tp)
        return args[1] if len(args) == 2 else Any
    return None


def _sequence_element_type(tp: Any) -> Optional[Any]:
    if tp is str or tp is bytes:
        return None
    origin = typing.get_origin(tp)
    if origin in (list, set, frozenset, tuple, typing.List, typing.Sequence):
        args = typing.get_args(tp)
        return args[0] if args else Any
    return None


def _expect(node: Any, py_type: type, label: str) -> Any:
    if isinstance(node, bool) and py_type is not bool:
        raise JailValidationError(f"Expected {label}, got boolean.")
    if not isinstance(node, py_type):
        raise JailValidationError(f"Expected {label}, got {_kind(node)}.")
    return node


def _parse(node: Any, parser, label: str) -> Any:
    if not isinstance(node, str):
        raise JailValidationError(f"Expected {label} string, got {_kind(node)}.")
    try:
        return parser(node)
    except (ValueError, TypeError) as ex:
        raise JailValidationError(f"'{node}' is not a valid {label}.") from ex


def _kind(node: Any) -> str:
    if node is None:
        return "null"
    if isinstance(node, bool):
        return "boolean"
    if isinstance(node, str):
        return "string"
    if isinstance(node, (int, float)):
        return "number"
    if isinstance(node, list):
        return "array"
    if isinstance(node, dict):
        return "object"
    return type(node).__name__


def _name(tp: Any) -> str:
    return getattr(tp, "__name__", str(tp))
