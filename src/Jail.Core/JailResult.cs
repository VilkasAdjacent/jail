using Jail.Core.Locking;

namespace Jail.Core;

/// <summary>The outcome of a build: the typed value plus metadata about how it was produced.</summary>
public sealed record JailResult<T>(
    T Value,
    bool CacheHit,
    JailLock Lock,
    int TokensUsed);

/// <summary>Thrown when the model's JSON never validates against the schema, or when a
/// <see cref="CachePolicy.Frozen"/> build finds drift or a missing lock.</summary>
public sealed class JailBuildException(string message) : Exception(message);
