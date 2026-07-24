namespace Jail.Core;

/// <summary>Static convenience facade. Mirrors the shape of a normal config library:
/// point it at a file, get back a typed object.</summary>
public static class Jail
{
    public static async Task<T> LoadAsync<T>(string sourcePath, JailOptions? options = null, CancellationToken ct = default)
    {
        var result = await new JailCompiler(options ?? new JailOptions()).BuildAsync<T>(sourcePath, ct);
        return result.Value;
    }

    public static Task<JailResult<T>> BuildAsync<T>(string sourcePath, JailOptions options, CancellationToken ct = default) =>
        new JailCompiler(options).BuildAsync<T>(sourcePath, ct);
}
