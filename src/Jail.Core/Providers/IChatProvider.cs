using System.Text.Json;

namespace Jail.Core.Providers;

/// <summary>
/// The single seam between JAIL and the outside world. Everything network-facing
/// lives behind this interface so the rest of the pipeline stays testable.
/// </summary>
public interface IChatProvider
{
    /// <summary>Complete a chat request, optionally constrained to a JSON Schema.</summary>
    Task<ChatCompletion> CompleteAsync(ChatRequest request, CancellationToken ct = default);
}

public enum ChatRole { System, User, Assistant }

public sealed record ChatMessage(ChatRole Role, string Content);

public sealed record ChatRequest(
    string Model,
    IReadOnlyList<ChatMessage> Messages,
    JsonElement? ResponseSchema = null,
    double Temperature = 0);

public sealed record ChatCompletion(string Content, int? PromptTokens = null, int? CompletionTokens = null);
