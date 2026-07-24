using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace Jail.Core.Locking;

/// <summary>The on-disk lockfile model. Pins generated JSON to a fingerprint of its
/// inputs so builds are deterministic and CI never calls the model.</summary>
public sealed class JailLock
{
    [JsonPropertyName("version")] public int Version { get; init; } = 1;
    [JsonPropertyName("generated")] public DateTimeOffset Generated { get; init; }
    [JsonPropertyName("fingerprint")] public required string Fingerprint { get; init; }
    [JsonPropertyName("inputs")] public required LockInputs Inputs { get; init; }
    [JsonPropertyName("targetType")] public required string TargetType { get; init; }
    [JsonPropertyName("output")] public required JsonNode Output { get; init; }

    private static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public string Serialize() => JsonSerializer.Serialize(this, Options);

    public static JailLock? Deserialize(string json) =>
        JsonSerializer.Deserialize<JailLock>(json, Options);
}

public sealed class LockInputs
{
    [JsonPropertyName("sourceHash")] public required string SourceHash { get; init; }
    [JsonPropertyName("schemaHash")] public required string SchemaHash { get; init; }
    [JsonPropertyName("templateId")] public required string TemplateId { get; init; }
    [JsonPropertyName("model")] public required string Model { get; init; }
    [JsonPropertyName("providerParams")] public JsonObject? ProviderParams { get; init; }
}
