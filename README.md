<h1 align="center">🔒 JAIL</h1>
<p align="center"><em>Just AI, Lol</em> — a config format with no syntax.</p>

<p align="center">
  <a href="https://github.com/VilkasAdjacent/jail/actions/workflows/build.yml"><img alt="build" src="https://img.shields.io/github/actions/workflow/status/VilkasAdjacent/jail/build.yml?branch=main&logo=github"></a>
  <a href="https://www.nuget.org/packages/Jail.Core"><img alt="nuget" src="https://img.shields.io/nuget/v/Jail.Core?logo=nuget"></a>
  <a href="https://www.nuget.org/packages/Jail.Core"><img alt="downloads" src="https://img.shields.io/nuget/dt/Jail.Core?logo=nuget"></a>
  <img alt="dotnet" src="https://img.shields.io/badge/.NET-10.0-512BD4?logo=dotnet">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="powered by an llm" src="https://img.shields.io/badge/powered%20by-an%20LLM-ff69b4?logo=probot">
</p>

---

You write the config you want in **plain English**. At build time JAIL hands a
language model the *actual target type* — reflected into a JSON Schema — and makes
it emit JSON that deserializes into it. The result is pinned in a **lockfile**, so
your builds are deterministic and your CI never rolls dice.

```text
# server.jail
A web server on the standard HTTPS port, bound to all interfaces.
Log at info level. Allow up to 200 concurrent connections. Enable gzip.
Service name "checkout-api", region eu-west-1.
```

```csharp
ServerConfig cfg = await Jail.LoadAsync<ServerConfig>("server.jail");
// cfg.Port == 443, cfg.LogLevel == LogLevel.Info, cfg.MaxConnections == 200 ...
```

## How it works

1. Reflect your type into a JSON Schema (honoring `System.Text.Json` attributes).
2. Render a prompt template with the schema + your prose + any extra instructions.
3. If the lockfile's **fingerprint** still matches → return cached JSON, **0 tokens**.
4. Otherwise ask the model (OpenRouter by default), validate the JSON against the schema, and write the lockfile.
5. Deserialize into your strongly-typed object.

Commit your `.jail.lock` files. In CI you run `Frozen` mode — the model is never
called, the committed JSON is used, and the build is fully deterministic and free.

See **[design-v1.md](design-v1.md)** for the full design.

## CLI

```
jail build   server.jail --type MyApp.ServerConfig
jail check   server.jail       # CI gate: fail if the lock drifted from the source
jail explain server.jail       # print the exact prompt (dry run, 0 tokens)
jail freeze  server.jail       # regenerate + verify a frozen load
jail clean                     # delete .jail.lock files
```

API key via `OPENROUTER_API_KEY`. Never a flag.

## Ports

- **C# / .NET 10** — the reference implementation (`src/`, `tests/`).
- **Python 3.10+** — [`python/`](python/), a faithful port with the same pipeline,
  lockfile schema, and template ids. Core is stdlib-only; `jail.load(ServerConfig,
  "server.jail")`. See [python/README.md](python/README.md).

## Status

Design v1. Core (schema + lockfile + templates) is unit-tested against a fake
provider — no key needed to build or test. See [design-v1.md](design-v1.md) §14
for milestones.

## License

MIT.
