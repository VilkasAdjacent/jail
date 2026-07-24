"""Named, versioned prompt templates with three injection points.

Rendering is deliberately dumb ``{{var}}`` substitution — no expression engine — so a
config compiler cannot be talked into executing template logic. A template's ``id``
(e.g. ``default@1``) feeds the lockfile fingerprint, so editing a template invalidates
caches. The built-in template *text* is part of the portability spec: an id means the
same thing in every language implementation, so it is copied verbatim from the C# port.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class PromptContext:
    schema: str
    intent: str
    type_name: str
    instructions: Optional[str] = None


class PromptTemplate:
    def __init__(self, id: str, system_text: str, temperature: float = 0.0) -> None:
        self.id = id
        self.system_text = system_text
        self.temperature = temperature

    def render(self, ctx: PromptContext) -> str:
        return (
            self.system_text.replace("{{schema}}", ctx.schema)
            .replace("{{intent}}", ctx.intent)
            .replace("{{instructions}}", ctx.instructions or "")
            .replace("{{typeName}}", ctx.type_name)
        )


_DEFAULT_TEXT = """\
You are a configuration compiler. You convert a natural-language description of
desired settings into a single JSON document.

You MUST output JSON that validates against this JSON Schema and nothing else —
no prose, no markdown fences, no comments:

{{schema}}

The target type is {{typeName}}.

Rules:
- Output ONLY the JSON object.
- Every value must be justified by the description below. Do not invent values
  the description does not imply; if the schema requires a field the description
  is silent on, choose the most conventional default for that field's name/type.
- Respect enums exactly. Respect types exactly. Respect required fields.

Additional instructions (may be empty):
{{instructions}}

Description of the desired configuration:
{{intent}}"""

_STRICT_TEXT = """\
You are a strict configuration compiler. Emit JSON validating against this schema:

{{schema}}

Target type: {{typeName}}.

You fill ONLY values the description states explicitly. For any required field the
description does not mention, use the schema/type default and do not guess.
Output ONLY the JSON object — no prose, no fences.

{{instructions}}

Description:
{{intent}}"""

_CREATIVE_TEXT = """\
You are a helpful configuration compiler. Emit JSON validating against this schema:

{{schema}}

Target type: {{typeName}}.

Fill sensible, conventional defaults for anything the description leaves unstated —
do what the author most likely meant. Output ONLY the JSON object.

{{instructions}}

Description:
{{intent}}"""


class BuiltInTemplates:
    """The shipped templates. Their ids are stable across language implementations."""

    Default = PromptTemplate("default@1", _DEFAULT_TEXT, temperature=0.0)
    Strict = PromptTemplate("strict@1", _STRICT_TEXT, temperature=0.0)
    Creative = PromptTemplate("creative@1", _CREATIVE_TEXT, temperature=0.4)

    All = (Default, Strict, Creative)

    @classmethod
    def by_id(cls, id: str) -> PromptTemplate:
        for t in cls.All:
            if t.id == id:
                return t
        raise KeyError(f"No built-in template with id '{id}'.")
