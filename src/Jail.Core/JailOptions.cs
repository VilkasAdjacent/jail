using System.Text.Json;
using Jail.Core.Prompts;
using Jail.Core.Providers;

namespace Jail.Core;

public enum CachePolicy
{
    /// <summary>Use the lock when the fingerprint matches; regenerate on drift. (default)</summary>
    PreferLock,
    /// <summary>Use the lock when it matches; ERROR on drift or a missing lock. Use in CI.</summary>
    Frozen,
    /// <summary>Ignore the lock, always call the model, rewrite the lock.</summary>
    Regenerate,
}

public sealed class JailOptions
{
    /// <summary>The one seam to the outside world. Required to actually generate.</summary>
    public IChatProvider? Provider { get; init; }

    public string Model { get; init; } = "anthropic/claude-sonnet-5";

    public PromptTemplate Template { get; init; } = BuiltInTemplates.Default;

    /// <summary>Extra per-call instructions injected into the template.</summary>
    public string? Instructions { get; init; }

    public CachePolicy CachePolicy { get; init; } = CachePolicy.PreferLock;

    /// <summary>Naming policy applied when reflecting property names (matches your serializer).</summary>
    public JsonNamingPolicy? NamingPolicy { get; init; }

    /// <summary>Attempts to get schema-valid JSON before failing.</summary>
    public int MaxAttempts { get; init; } = 2;
}
