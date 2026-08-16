using Jail.Core;
using Xunit;

namespace Jail.Core.Tests;

public class JailCompilerTests : IDisposable
{
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "jail-tests-" + Guid.NewGuid().ToString("N"));

    public JailCompilerTests() => Directory.CreateDirectory(_dir);
    public void Dispose() => Directory.Delete(_dir, recursive: true);

    private const string Prose = "checkout-api on 443, info logging, 200 connections, gzip on, eu-west-1.";
    private const string Canned = """
        {"service_name":"checkout-api","port":443,"log_level":"Info","max_connections":200,"gzip_enabled":true}
        """;

    private string WriteSource()
    {
        var path = Path.Combine(_dir, "server.jail");
        File.WriteAllText(path, Prose);
        return path;
    }

    [Fact]
    public async Task Miss_Generates_And_Writes_Lock()
    {
        var source = WriteSource();
        var fake = new FakeChatProvider(Canned);
        var result = await new JailCompiler(new JailOptions { Provider = fake })
            .BuildAsync<ServerConfig>(source);

        Assert.False(result.CacheHit);
        Assert.Equal(1, fake.Calls);
        Assert.Equal(443, result.Value.Port);
        Assert.Equal(LogLevel.Info, result.Value.LogLevel);
        Assert.True(File.Exists(source + ".lock"));
    }

    [Fact]
    public async Task Hit_Spends_No_Calls()
    {
        var source = WriteSource();
        var fake = new FakeChatProvider(Canned);
        var options = new JailOptions { Provider = fake };

        await new JailCompiler(options).BuildAsync<ServerConfig>(source);   // miss → writes lock
        var second = await new JailCompiler(options).BuildAsync<ServerConfig>(source); // hit

        Assert.True(second.CacheHit);
        Assert.Equal(1, fake.Calls);           // provider called exactly once, ever
        Assert.Equal(0, second.TokensUsed);
    }

    [Fact]
    public async Task Drift_Regenerates()
    {
        var source = WriteSource();
        var fake = new FakeChatProvider(Canned);
        var options = new JailOptions { Provider = fake };

        await new JailCompiler(options).BuildAsync<ServerConfig>(source);
        File.WriteAllText(source, Prose + " Also disable gzip."); // change the prose → drift

        var again = await new JailCompiler(options).BuildAsync<ServerConfig>(source);
        Assert.False(again.CacheHit);
        Assert.Equal(2, fake.Calls);
    }

    [Fact]
    public async Task Regenerate_Bypasses_Matching_Lock_And_Rewrites_It()
    {
        var source = WriteSource();
        var fake = new FakeChatProvider(Canned);
        var options = new JailOptions { Provider = fake };

        await new JailCompiler(options).BuildAsync<ServerConfig>(source);   // warm: writes a matching lock
        Assert.Equal(1, fake.Calls);

        var again = await new JailCompiler(new JailOptions { Provider = fake, CachePolicy = CachePolicy.Regenerate })
            .BuildAsync<ServerConfig>(source);

        Assert.False(again.CacheHit);
        Assert.Equal(2, fake.Calls);              // provider called despite the matching lock
        Assert.Equal(443, again.Value.Port);
        Assert.True(File.Exists(source + ".lock")); // lock still present (rewritten)
    }

    [Fact]
    public async Task Regenerate_Then_Frozen_Load_Succeeds_Without_Extra_Calls()
    {
        var source = WriteSource();
        var fake = new FakeChatProvider(Canned);

        var regenerated = await new JailCompiler(new JailOptions { Provider = fake, CachePolicy = CachePolicy.Regenerate })
            .BuildAsync<ServerConfig>(source);
        Assert.False(regenerated.CacheHit);
        Assert.Equal(1, fake.Calls);

        var frozen = await new JailCompiler(new JailOptions { Provider = fake, CachePolicy = CachePolicy.Frozen })
            .BuildAsync<ServerConfig>(source);

        Assert.True(frozen.CacheHit);
        Assert.Equal(1, fake.Calls);              // zero extra provider calls
        Assert.Equal(443, frozen.Value.Port);
    }

    [Fact]
    public async Task Frozen_Throws_On_Missing_Lock()
    {
        var source = WriteSource();
        var options = new JailOptions { Provider = new FakeChatProvider(Canned), CachePolicy = CachePolicy.Frozen };

        await Assert.ThrowsAsync<JailBuildException>(
            () => new JailCompiler(options).BuildAsync<ServerConfig>(source));
    }

    [Fact]
    public async Task Frozen_Uses_Matching_Lock_Without_Calling_Model()
    {
        var source = WriteSource();
        var warmFake = new FakeChatProvider(Canned);
        await new JailCompiler(new JailOptions { Provider = warmFake }).BuildAsync<ServerConfig>(source);

        var coldFake = new FakeChatProvider(Canned);
        var result = await new JailCompiler(new JailOptions { Provider = coldFake, CachePolicy = CachePolicy.Frozen })
            .BuildAsync<ServerConfig>(source);

        Assert.True(result.CacheHit);
        Assert.Equal(0, coldFake.Calls);
    }
}
