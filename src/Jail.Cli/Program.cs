using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;
using Jail.Core;
using Jail.Core.Locking;
using Jail.Core.Prompts;
using Jail.Core.Providers;
using Jail.Core.Schema;

// Deliberately dependency-free arg handling — the CLI is a thin shell over Jail.Core.
// Exit codes: 0 ok · 1 drift/validation · 2 usage · 3 provider error.

if (args.Length == 0) { Usage(); return 2; }

var command = args[0];
var rest = args[1..];

try
{
    return command switch
    {
        "build" => await Build(rest),
        "freeze" => await Freeze(rest),
        "check" => Check(rest),
        "explain" => Explain(rest),
        "clean" => Clean(rest),
        "-h" or "--help" or "help" => Usage(),
        _ => Unknown(command),
    };
}
catch (JailBuildException ex)
{
    Console.Error.WriteLine($"error: {ex.Message}");
    return 1;
}

// --- commands -------------------------------------------------------------

async Task<int> Build(string[] a)
{
    if (!TryResolveType(a, out var type, out var source)) return 2;

    var key = Environment.GetEnvironmentVariable("OPENROUTER_API_KEY");
    if (string.IsNullOrWhiteSpace(key))
    {
        Console.Error.WriteLine("error: OPENROUTER_API_KEY is not set.");
        return 3;
    }

    var options = new JailOptions
    {
        Provider = new OpenRouterProvider(key),
        Model = Opt(a, "--model") ?? "anthropic/claude-sonnet-5",
        Template = BuiltInTemplates.ById(Opt(a, "--template") ?? "default@1"),
        Instructions = Opt(a, "--note"),
    };

    var result = await InvokeBuild(type, source, options);
    Console.WriteLine($"{(result.CacheHit ? "cache hit" : "generated")} — {result.TokensUsed} tokens → {JailCompiler.LockPathFor(source)}");
    return 0;
}

async Task<int> Freeze(string[] a)
{
    if (!TryResolveType(a, out var type, out var source)) return 2;

    var key = Environment.GetEnvironmentVariable("OPENROUTER_API_KEY");
    if (string.IsNullOrWhiteSpace(key))
    {
        Console.Error.WriteLine("error: OPENROUTER_API_KEY is not set.");
        return 3;
    }

    // Same inputs as build so the regenerated lock's fingerprint matches `jail check`.
    var provider = new OpenRouterProvider(key);
    var model = Opt(a, "--model") ?? "anthropic/claude-sonnet-5";
    var template = BuiltInTemplates.ById(Opt(a, "--template") ?? "default@1");
    var instructions = Opt(a, "--note");

    // 1. Force regeneration of the lock, bypassing any matching cache entry.
    var regenerateOptions = new JailOptions
    {
        Provider = provider,
        Model = model,
        Template = template,
        Instructions = instructions,
        CachePolicy = CachePolicy.Regenerate,
    };
    var regenerated = await InvokeBuild(type, source, regenerateOptions);
    Console.WriteLine($"generated — {regenerated.TokensUsed} tokens → {JailCompiler.LockPathFor(source)}");

    // 2. Verify the regenerated lock loads in Frozen mode (a cache hit, zero extra calls).
    var frozenOptions = new JailOptions
    {
        Provider = provider,
        Model = model,
        Template = template,
        Instructions = instructions,
        CachePolicy = CachePolicy.Frozen,
    };
    await InvokeBuild(type, source, frozenOptions);
    Console.WriteLine($"ok: {JailCompiler.LockPathFor(source)} loads in Frozen mode.");
    return 0;
}

int Check(string[] a)
{
    if (!TryResolveType(a, out var type, out var source)) return 2;

    var lockPath = JailCompiler.LockPathFor(source);
    if (!File.Exists(lockPath))
    {
        Console.Error.WriteLine($"drift: no lockfile at '{lockPath}'.");
        return 1;
    }

    var expected = ComputeFingerprint(type, source, Opt(a, "--template") ?? "default@1", Opt(a, "--model") ?? "anthropic/claude-sonnet-5");
    var actual = JailLock.Deserialize(File.ReadAllText(lockPath))?.Fingerprint;
    if (expected != actual)
    {
        Console.Error.WriteLine($"drift: '{lockPath}' does not match current inputs. Regenerate.");
        return 1;
    }
    Console.WriteLine($"ok: {lockPath} matches.");
    return 0;
}

int Explain(string[] a)
{
    if (!TryResolveType(a, out var type, out var source)) return 2;

    var template = BuiltInTemplates.ById(Opt(a, "--template") ?? "default@1");
    var schema = JsonSchemaGenerator.Generate(type).ToJsonString(new JsonSerializerOptions { WriteIndented = true });
    var prompt = template.Render(new PromptContext(schema, File.ReadAllText(source), type.FullName ?? type.Name, Opt(a, "--note")));
    Console.WriteLine(prompt);
    return 0;
}

int Clean(string[] a)
{
    var glob = a.FirstOrDefault(x => !x.StartsWith('-')) ?? "*.jail.lock";
    var dir = Path.GetDirectoryName(Path.GetFullPath(glob));
    dir = string.IsNullOrEmpty(dir) ? Directory.GetCurrentDirectory() : dir;
    var pattern = Path.GetFileName(glob);
    var count = 0;
    foreach (var f in Directory.EnumerateFiles(dir, pattern))
    {
        File.Delete(f);
        count++;
        Console.WriteLine($"deleted {f}");
    }
    Console.WriteLine($"{count} lockfile(s) removed.");
    return 0;
}

// --- helpers --------------------------------------------------------------

int Usage()
{
    Console.WriteLine("""
        jail — Just AI, Lol

          jail build   <file.jail> --type <FullName> --assembly <path.dll> [--model …] [--template …] [--note …]
          jail freeze  <file.jail> --type <FullName> --assembly <path.dll> [--model …] [--template …] [--note …]
          jail check   <file.jail> --type <FullName> --assembly <path.dll> [--model …] [--template …]
          jail explain <file.jail> --type <FullName> --assembly <path.dll> [--template …] [--note …]
          jail clean   [glob]

        API key via OPENROUTER_API_KEY. See design-v1.md.
        """);
    return 2;
}

int Unknown(string c) { Console.Error.WriteLine($"unknown command '{c}'"); Usage(); return 2; }

static string? Opt(string[] a, string name)
{
    var i = Array.IndexOf(a, name);
    return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
}

static bool TryResolveType(string[] a, out Type type, out string source)
{
    type = typeof(object);
    source = a.FirstOrDefault(x => !x.StartsWith('-')) ?? "";
    var typeName = Opt(a, "--type");
    var asmPath = Opt(a, "--assembly");

    if (string.IsNullOrEmpty(source)) { Console.Error.WriteLine("error: missing <file.jail>."); return false; }
    if (typeName is null || asmPath is null) { Console.Error.WriteLine("error: --type and --assembly are required."); return false; }

    var asm = Assembly.LoadFrom(Path.GetFullPath(asmPath));
    var resolved = asm.GetType(typeName);
    if (resolved is null) { Console.Error.WriteLine($"error: type '{typeName}' not found in {asmPath}."); return false; }
    type = resolved;
    return true;
}

static string ComputeFingerprint(Type type, string source, string templateId, string model)
{
    var schemaText = JsonSchemaGenerator.Generate(type).ToJsonString(new JsonSerializerOptions { WriteIndented = false });
    var template = BuiltInTemplates.ById(templateId);
    var providerParams = new JsonObject { ["temperature"] = template.Temperature }.ToJsonString();
    return Fingerprint.Compute(
        Fingerprint.Sha256(Fingerprint.CanonicalizeSource(source)),
        Fingerprint.Sha256(schemaText),
        templateId, model, providerParams);
}

// Build<T> via reflection since the CLI resolves T at runtime.
static Task<dynamic> InvokeBuild(Type type, string source, JailOptions options)
{
    var compiler = new JailCompiler(options);
    var method = typeof(JailCompiler).GetMethod(nameof(JailCompiler.BuildAsync))!.MakeGenericMethod(type);
    var task = method.Invoke(compiler, [source, CancellationToken.None])!;
    return AwaitDynamic(task);
}

static async Task<dynamic> AwaitDynamic(object task)
{
    await (Task)task;
    return ((dynamic)task).Result;
}
