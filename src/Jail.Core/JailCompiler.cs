using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;
using Jail.Core.Locking;
using Jail.Core.Prompts;
using Jail.Core.Providers;
using Jail.Core.Schema;

namespace Jail.Core;

/// <summary>
/// Orchestrates the seven-step pipeline (see design-v1 §3): load source, reflect a
/// schema, render the prompt, check the lock, generate on a miss, validate, and pin
/// the result. Never touches the network directly — all model calls go through
/// <see cref="JailOptions.Provider"/>.
/// </summary>
public sealed class JailCompiler(JailOptions options)
{
    private static readonly JsonSerializerOptions SchemaHashOptions = new() { WriteIndented = false };

    // Deserialization must match what the schema promises the model: string enums.
    private static readonly JsonSerializerOptions DeserializeOptions =
        new() { Converters = { new JsonStringEnumConverter() } };

    public Task<JailResult<T>> BuildAsync<T>(string sourcePath, CancellationToken ct = default)
    {
        var source = File.ReadAllText(sourcePath);
        return BuildFromSourceAsync<T>(source, LockPathFor(sourcePath), ct);
    }

    public async Task<JailResult<T>> BuildFromSourceAsync<T>(string source, string lockPath, CancellationToken ct = default)
    {
        var type = typeof(T);

        // 2. Reflect the schema.
        var schema = JsonSchemaGenerator.Generate(type, options.NamingPolicy);
        var schemaText = schema.ToJsonString(SchemaHashOptions);

        // Compute the fingerprint of everything that can change the output.
        var sourceHash = Fingerprint.Sha256(Fingerprint.CanonicalizeSource(source));
        var schemaHash = Fingerprint.Sha256(schemaText);
        var providerParams = new JsonObject { ["temperature"] = options.Template.Temperature };
        var providerParamsCanonical = providerParams.ToJsonString(SchemaHashOptions);
        var fingerprint = Fingerprint.Compute(
            sourceHash, schemaHash, options.Template.Id, options.Model, providerParamsCanonical);

        // 4. Cache check.
        var existing = TryReadLock(lockPath);
        var lockMatches = existing is not null && existing.Fingerprint == fingerprint;

        if (options.CachePolicy != CachePolicy.Regenerate && lockMatches)
            return new JailResult<T>(Deserialize<T>(existing!.Output), CacheHit: true, existing!, TokensUsed: 0);

        if (options.CachePolicy == CachePolicy.Frozen)
            throw new JailBuildException(existing is null
                ? $"Frozen build: no lockfile at '{lockPath}'. Run `jail build` and commit the lock."
                : $"Frozen build: '{lockPath}' is stale (inputs changed). Regenerate and commit the lock.");

        // 5. Generate. Requires a provider.
        if (options.Provider is null)
            throw new JailBuildException("No IChatProvider configured; cannot generate. Set JailOptions.Provider.");

        var prompt = options.Template.Render(new PromptContext(schemaText, source, type.FullName ?? type.Name, options.Instructions));
        var request = new ChatRequest(
            options.Model,
            [new ChatMessage(ChatRole.System, prompt)],
            ResponseSchema: JsonDocument.Parse(schemaText).RootElement,
            Temperature: options.Template.Temperature);

        int tokens = 0;
        Exception? lastError = null;

        for (var attempt = 1; attempt <= Math.Max(1, options.MaxAttempts); attempt++)
        {
            var completion = await options.Provider.CompleteAsync(request, ct);
            tokens += (completion.PromptTokens ?? 0) + (completion.CompletionTokens ?? 0);
            try
            {
                // 6. Validate by materializing into T (STJ is the validator of record).
                var output = JsonNode.Parse(StripFences(completion.Content))
                             ?? throw new JailBuildException("Model returned empty/invalid JSON.");
                var value = Deserialize<T>(output);

                // 7. Pin the result.
                var jailLock = new JailLock
                {
                    Generated = DateTimeOffset.UtcNow,
                    Fingerprint = fingerprint,
                    TargetType = type.FullName ?? type.Name,
                    Output = output,
                    Inputs = new LockInputs
                    {
                        SourceHash = sourceHash,
                        SchemaHash = schemaHash,
                        TemplateId = options.Template.Id,
                        Model = options.Model,
                        ProviderParams = providerParams,
                    },
                };
                File.WriteAllText(lockPath, jailLock.Serialize());
                return new JailResult<T>(value, CacheHit: false, jailLock, tokens);
            }
            catch (Exception ex) when (ex is JsonException or JailBuildException)
            {
                lastError = ex;
            }
        }

        throw new JailBuildException($"Model failed to produce schema-valid JSON after {options.MaxAttempts} attempt(s): {lastError?.Message}");
    }

    private static T Deserialize<T>(JsonNode node) =>
        node.Deserialize<T>(DeserializeOptions) ?? throw new JailBuildException($"JSON deserialized to null for {typeof(T).Name}.");

    private static JailLock? TryReadLock(string lockPath) =>
        File.Exists(lockPath) ? JailLock.Deserialize(File.ReadAllText(lockPath)) : null;

    public static string LockPathFor(string sourcePath) => sourcePath + ".lock";

    /// <summary>Defensive: strip ```json fences if a model ignores the "no fences" rule.</summary>
    private static string StripFences(string s)
    {
        s = s.Trim();
        if (!s.StartsWith("```")) return s;
        var firstNewline = s.IndexOf('\n');
        if (firstNewline < 0) return s;
        s = s[(firstNewline + 1)..];
        var lastFence = s.LastIndexOf("```", StringComparison.Ordinal);
        return (lastFence >= 0 ? s[..lastFence] : s).Trim();
    }
}
