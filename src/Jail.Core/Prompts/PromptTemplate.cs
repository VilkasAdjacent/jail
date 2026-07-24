namespace Jail.Core.Prompts;

/// <summary>
/// A named, versioned prompt with three injection points. Rendering is deliberately
/// dumb <c>{{var}}</c> substitution — no expression engine — so a config compiler
/// cannot be talked into executing template logic. The <see cref="Id"/> feeds the
/// lockfile fingerprint, so editing a template invalidates caches.
/// </summary>
public sealed class PromptTemplate
{
    public string Id { get; }
    public double Temperature { get; }
    public string SystemText { get; }

    public PromptTemplate(string id, string systemText, double temperature = 0)
    {
        Id = id;
        SystemText = systemText;
        Temperature = temperature;
    }

    public string Render(PromptContext ctx) =>
        SystemText
            .Replace("{{schema}}", ctx.Schema)
            .Replace("{{intent}}", ctx.Intent)
            .Replace("{{instructions}}", ctx.Instructions ?? string.Empty)
            .Replace("{{typeName}}", ctx.TypeName);
}

public sealed record PromptContext(string Schema, string Intent, string TypeName, string? Instructions = null);
