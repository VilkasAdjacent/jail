using System.Text.Json.Serialization;
using Jail.Core.Providers;

namespace Jail.Core.Tests;

/// <summary>A provider that returns canned JSON and counts calls. Lets the full
/// pipeline be tested with zero network and zero tokens.</summary>
public sealed class FakeChatProvider(string cannedJson) : IChatProvider
{
    public int Calls { get; private set; }

    public Task<ChatCompletion> CompleteAsync(ChatRequest request, CancellationToken ct = default)
    {
        Calls++;
        return Task.FromResult(new ChatCompletion(cannedJson, PromptTokens: 10, CompletionTokens: 5));
    }
}

public enum LogLevel { Trace, Debug, Info, Warn, Error }

public sealed record ServerConfig(
    [property: JsonPropertyName("service_name")] string ServiceName,
    [property: JsonPropertyName("port")] int Port,
    [property: JsonPropertyName("log_level")] LogLevel LogLevel,
    [property: JsonPropertyName("max_connections")] int MaxConnections,
    [property: JsonPropertyName("gzip_enabled")] bool GzipEnabled);
