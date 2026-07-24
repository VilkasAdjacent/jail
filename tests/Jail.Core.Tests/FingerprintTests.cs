using Jail.Core.Locking;
using Xunit;

namespace Jail.Core.Tests;

public class FingerprintTests
{
    [Fact]
    public void Same_Inputs_Same_Fingerprint()
    {
        var a = Fingerprint.Compute("sha256:s", "sha256:sc", "default@1", "m", "{}");
        var b = Fingerprint.Compute("sha256:s", "sha256:sc", "default@1", "m", "{}");
        Assert.Equal(a, b);
    }

    [Theory]
    [InlineData("sha256:X", "sha256:sc", "default@1", "m", "{}")]
    [InlineData("sha256:s", "sha256:X", "default@1", "m", "{}")]
    [InlineData("sha256:s", "sha256:sc", "strict@1", "m", "{}")]
    [InlineData("sha256:s", "sha256:sc", "default@1", "other-model", "{}")]
    public void Any_Input_Change_Changes_Fingerprint(string src, string schema, string tmpl, string model, string p)
    {
        var baseline = Fingerprint.Compute("sha256:s", "sha256:sc", "default@1", "m", "{}");
        var changed = Fingerprint.Compute(src, schema, tmpl, model, p);
        Assert.NotEqual(baseline, changed);
    }

    [Fact]
    public void Canonicalize_Strips_Comments_And_Normalizes_Newlines()
    {
        var a = Fingerprint.CanonicalizeSource("# comment\r\nport 443\r\n");
        var b = Fingerprint.CanonicalizeSource("port 443");
        Assert.Equal(b, a);
    }
}
