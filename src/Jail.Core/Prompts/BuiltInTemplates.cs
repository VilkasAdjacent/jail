namespace Jail.Core.Prompts;

/// <summary>The shipped templates. Their text is part of the portability spec — an
/// id like <c>default@1</c> means the same thing in every language implementation.</summary>
public static class BuiltInTemplates
{
    public static readonly PromptTemplate Default = new("default@1", DefaultText, temperature: 0);
    public static readonly PromptTemplate Strict = new("strict@1", StrictText, temperature: 0);
    public static readonly PromptTemplate Creative = new("creative@1", CreativeText, temperature: 0.4);

    public static IReadOnlyList<PromptTemplate> All { get; } = [Default, Strict, Creative];

    public static PromptTemplate ById(string id) =>
        All.FirstOrDefault(t => t.Id == id)
        ?? throw new KeyNotFoundException($"No built-in template with id '{id}'.");

    private const string DefaultText = """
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
        {{intent}}
        """;

    private const string StrictText = """
        You are a strict configuration compiler. Emit JSON validating against this schema:

        {{schema}}

        Target type: {{typeName}}.

        You fill ONLY values the description states explicitly. For any required field the
        description does not mention, use the schema/type default and do not guess.
        Output ONLY the JSON object — no prose, no fences.

        {{instructions}}

        Description:
        {{intent}}
        """;

    private const string CreativeText = """
        You are a helpful configuration compiler. Emit JSON validating against this schema:

        {{schema}}

        Target type: {{typeName}}.

        Fill sensible, conventional defaults for anything the description leaves unstated —
        do what the author most likely meant. Output ONLY the JSON object.

        {{instructions}}

        Description:
        {{intent}}
        """;
}
