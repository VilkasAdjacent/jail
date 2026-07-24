using System.Security.Cryptography;
using System.Text;

namespace Jail.Core.Locking;

/// <summary>
/// Stable hashing of the inputs that determine generated output. If the fingerprint
/// matches the lockfile, the cached JSON is reused and no tokens are spent. Wall-clock
/// time and run count deliberately do NOT feed the fingerprint, so builds reproduce.
/// </summary>
public static class Fingerprint
{
    /// <summary>SHA-256 of UTF-8 bytes, formatted as <c>sha256:hex</c>.</summary>
    public static string Sha256(string content)
    {
        var bytes = SHA256.HashData(Encoding.UTF8.GetBytes(content));
        return "sha256:" + Convert.ToHexStringLower(bytes);
    }

    /// <summary>Canonicalize a .jail source before hashing: normalize newlines to LF,
    /// strip leading '#' comment lines, and trim a trailing newline.</summary>
    public static string CanonicalizeSource(string source)
    {
        var normalized = source.Replace("\r\n", "\n").Replace("\r", "\n");
        var kept = normalized
            .Split('\n')
            .Where(line => !line.TrimStart().StartsWith('#'));
        return string.Join('\n', kept).TrimEnd('\n');
    }

    /// <summary>Combine the four cache keys into one fingerprint. Order is fixed and
    /// specified so implementations in other languages produce byte-identical hashes.</summary>
    public static string Compute(string sourceHash, string schemaHash, string templateId, string model, string canonicalProviderParams)
    {
        var joined = string.Join('‖', sourceHash, schemaHash, templateId, model, canonicalProviderParams);
        return Sha256(joined);
    }
}
