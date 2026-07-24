# JAIL — Just AI, Lol · Design v1

> **JAIL** is a config format with no syntax. You write, in plain English, the
> config you want. At build time a language model is handed the *actual target
> type* (as a JSON Schema) and told to emit JSON that deserializes into it.
> The output is pinned in a lockfile so your build stays deterministic and your
> CI doesn't roll dice.
>
> It is a joke. It is also, annoyingly, a coherent piece of software. That is the
> whole bit.

- **Name:** JAIL (Just AI, Lol) — pronounced "jail"
- **File extension:** `.jail`
- **Lockfile:** `<name>.jail.lock`
- **Status:** design v1 (pre-implementation)
- **Primary implementation:** C# / .NET 10, packaged for reuse in other languages

---

## 1. The premise (a.k.a. why this exists)

Every config format is a contract between *what a human means* and *what a program
can parse*. YAML, TOML, JSON, HCL — they all make the human meet the machine
halfway by learning syntax.

JAIL deletes the halfway point. The human writes intent. The machine (an LLM,
grounded in the exact type it must produce) does the meeting. The `.jail` file is
just prose:

```text
# server.jail
A web server listening on the standard HTTPS port, bound to all interfaces.
Log at info level. Allow up to 200 concurrent connections. Enable gzip.
The service is called "checkout-api" and runs in the eu-west-1 region.
```

At build time JAIL reflects your `ServerConfig` type, generates a JSON Schema,
asks the model to satisfy the prose *within that schema*, validates the result,
and writes it to the lockfile. Your code calls `Jail.Load<ServerConfig>(...)` and
gets a strongly-typed object. Same as any config library — except the parser is a
model and the grammar is "vibes."

**The joke lands because it is built like it's serious.** Lockfiles, schema
grounding, deterministic CI, provider abstraction, unit tests, badges. Every one
of those is a real engineering decision that a real config library would make.
We just make them in service of a load-bearing gag.

---

## 2. Design goals

| # | Goal | Why it matters to the joke |
|---|------|----------------------------|
| G1 | **Deterministic builds** | A config format that changes its own values on every run is a toy. A lockfile makes it a *format*. |
| G2 | **Type-grounded generation** | The LLM is never asked "make me a config." It's handed a schema and constrained to it. This is the "someone put effort in" signal. |
| G3 | **Library-first, CLI on top** | Same as `System.Text.Json`. The CLI is a thin shell over the library. |
| G4 | **Provider-agnostic, OpenRouter default** | One `IChatProvider` interface. OpenRouter is the default impl; nothing in the core knows about it. |
| G5 | **Portable design** | The spec (file layout, lockfile schema, prompt contract) is language-neutral so a `jail-py` / `jail-rs` could interop on the same lockfiles. |
| G6 | **Fail loud, fail early** | If the model returns JSON that doesn't validate against the schema, that's a build error, not a runtime surprise. |
| G7 | **Zero tokens on the happy path** | A cache hit spends nothing. You only pay when the source, schema, model, or prompt actually changes. |

### Non-goals
- Being a good idea.
- Runtime regeneration in production (frozen lockfiles ship; the LLM is a *build-time* dependency).
- Beating real config formats on anything except comedic value.

---

## 3. Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │                 Jail.Core                    │
                    │                                              │
  server.jail ─────▶│  1. Source loader                           │
  (prose)           │        │                                    │
                    │        ▼                                    │
  ServerConfig ────▶│  2. JsonSchemaGenerator  (reflection)       │
  (Type)            │        │                                    │
                    │        ▼                                    │
  template ────────▶│  3. PromptTemplate.Render(schema, prose, …) │
  (default/strict)  │        │                                    │
                    │        ▼                                    │
                    │  4. Cache check ──── hit ──▶ return cached   │
                    │        │ miss                               │
                    │        ▼                                    │
                    │  5. IChatProvider.CompleteAsync ────────────┼──▶ OpenRouter
                    │        │                                    │
                    │        ▼                                    │
                    │  6. Validate JSON against schema            │
                    │        │                                    │
                    │        ▼                                    │
                    │  7. Write <name>.jail.lock, deserialize     │
                    └────────────────────┬────────────────────────┘
                                         ▼
                                  ServerConfig instance
```

### Projects

```
Jail.sln
├── src/
│   ├── Jail.Core/          # the library — no CLI, no I/O assumptions beyond files
│   │   ├── JailCompiler.cs        # orchestrator (the 7 steps above)
│   │   ├── Jail.cs                # static facade: Jail.Load<T>, Jail.BuildAsync<T>
│   │   ├── JailOptions.cs         # model, provider, template, cache policy
│   │   ├── JailResult.cs
│   │   ├── Schema/
│   │   │   └── JsonSchemaGenerator.cs
│   │   ├── Prompts/
│   │   │   ├── PromptTemplate.cs
│   │   │   └── BuiltInTemplates.cs
│   │   ├── Locking/
│   │   │   ├── JailLock.cs        # lockfile model + (de)serialization
│   │   │   └── Fingerprint.cs     # stable hashing of inputs
│   │   └── Providers/
│   │       ├── IChatProvider.cs
│   │       └── OpenRouterProvider.cs
│   └── Jail.Cli/           # `jail` command — thin shell over Jail.Core
│       └── Program.cs
└── tests/
    └── Jail.Core.Tests/    # everything deterministic is unit-tested
```

The rule: **`Jail.Core` never talks to a network directly.** It talks to
`IChatProvider`. Tests inject a fake provider and exercise the entire pipeline
without spending a token. That's how the "config parser" stays testable despite
the parser being a language model.

---

## 4. Type reflection → JSON Schema

We honor `System.Text.Json` semantics *and* emit a real JSON Schema. The schema is
what grounds the model; STJ is what deserializes and validates the result. Using
both means the same attributes that control serialization control generation — no
second source of truth.

Recognized annotations:

| Attribute | Effect on schema |
|-----------|------------------|
| `[JsonPropertyName("x")]` | property key is `x` |
| `[JsonIgnore]` | property omitted from schema |
| `[JsonRequired]` / non-nullable value type | added to `required` |
| `JsonSerializerOptions.PropertyNamingPolicy` | applied to all keys |
| `[JsonConverter]` | best-effort; type treated as `string` unless overridden |
| `enum` types | `"enum": [...]` with the member names |
| `[Description]` (`System.ComponentModel`) | `"description"` — becomes a hint to the model |

Example:

```csharp
public sealed record ServerConfig(
    [property: JsonPropertyName("service_name")]
    [property: Description("Human-readable service identifier, kebab-case")]
    string ServiceName,

    [property: JsonPropertyName("port")]
    int Port,

    [property: JsonPropertyName("log_level")]
    LogLevel LogLevel,

    [property: JsonPropertyName("max_connections")]
    int MaxConnections,

    bool GzipEnabled);

public enum LogLevel { Trace, Debug, Info, Warn, Error }
```

reflects to:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": ["service_name", "port", "log_level", "max_connections", "gzipEnabled"],
  "properties": {
    "service_name": { "type": "string", "description": "Human-readable service identifier, kebab-case" },
    "port": { "type": "integer" },
    "log_level": { "type": "string", "enum": ["Trace", "Debug", "Info", "Warn", "Error"] },
    "max_connections": { "type": "integer" },
    "gzipEnabled": { "type": "boolean" }
  }
}
```

`additionalProperties: false` is deliberate: it lets us reject models that
hallucinate extra keys. Where the provider supports **structured outputs /
JSON-schema-constrained decoding** (OpenRouter exposes this per-model via
`response_format`), we pass the schema directly so the model *can't* return
non-conforming JSON. Where it doesn't, we validate after the fact and fail G6-style.

> **v1 scope note:** nested objects, arrays, dictionaries, and nullable reference
> types are in scope. Polymorphism (`[JsonDerivedType]`), open generics, and custom
> converters get best-effort treatment with a documented escape hatch (treat as
> `string`, let the converter sort it out). We are not writing a full JSON Schema
> compiler for a joke — but we *are* covering the 90% that makes demos work.

---

## 5. The lockfile (the load-bearing part of the gag)

The lockfile is what turns "ask an LLM every time" into "a config format." It
pins the generated JSON to a **fingerprint** of everything that could change the
output. If the fingerprint matches, we return the cached JSON and spend zero
tokens. If anything drifts, we regenerate (or, in `--frozen` mode, error).

### `server.jail.lock`

```json
{
  "version": 1,
  "generated": "2026-07-24T18:31:04Z",
  "fingerprint": "sha256:7b9c…e2",
  "inputs": {
    "sourceHash": "sha256:…",     // the .jail prose
    "schemaHash": "sha256:…",     // reflected JSON Schema (canonicalized)
    "templateId": "default@1",
    "model": "anthropic/claude-sonnet-5",
    "providerParams": { "temperature": 0 }
  },
  "targetType": "MyApp.ServerConfig",
  "output": {
    "service_name": "checkout-api",
    "port": 443,
    "log_level": "Info",
    "max_connections": 200,
    "gzipEnabled": true
  }
}
```

### Fingerprint = `sha256(sourceHash ‖ schemaHash ‖ templateId ‖ model ‖ canonical(providerParams))`

Change the prose, the type, the template, or the model → new fingerprint →
regeneration. Nothing else does. Notably, **wall-clock time and run count do not
feed the fingerprint**, so builds are reproducible.

### Cache policies (`JailOptions.CachePolicy`)

| Policy | Behavior | Use |
|--------|----------|-----|
| `PreferLock` (default) | Use lock if fingerprint matches; regenerate on drift | local dev |
| `Frozen` | Use lock if it matches; **error** on drift or missing lock | CI, production builds |
| `Regenerate` | Ignore the lock, always call the model, rewrite it | "I changed my mind about the vibes" |

`Frozen` is what you run in CI. It guarantees the model is never called during a
release build — the JSON was decided when someone ran `jail build` locally and
committed the lockfile. **Commit your `.jail.lock` files.** (This is the same
social contract as `package-lock.json`; we lean into the familiarity.)

---

## 6. Prompt templates

Templates are named, versioned text with three injection points. Shipped
built-ins plus user-supplied `.jailprompt` files. A template's `id` (e.g.
`default@1`) is part of the fingerprint, so editing a template invalidates caches.

Injection variables:

- `{{schema}}` — the reflected JSON Schema
- `{{intent}}` — the `.jail` prose
- `{{instructions}}` — extra per-call instructions (from `JailOptions` or CLI `--note`)
- `{{typeName}}` — the fully-qualified target type name (context flavor)

### Built-in templates

| id | Personality | Temperature | When |
|----|-------------|-------------|------|
| `default@1` | Neutral, literal, no embellishment | 0 | default |
| `strict@1` | Refuses to infer; fills only what the prose states, uses schema defaults otherwise, complains in a sidecar note | 0 | you want auditability |
| `creative@1` | Fills reasonable defaults for anything unstated, "does what you meant" | 0.4 | prototyping |

### `default@1` (sketch)

```text
You are a configuration compiler. You convert a natural-language description of
desired settings into a single JSON document.

You MUST output JSON that validates against this JSON Schema and nothing else —
no prose, no markdown fences, no comments:

{{schema}}

The target type is {{typeName}}.

Rules:
- Output ONLY the JSON object.
- Every value must be justified by the description below. Do not invent values
  the description does not imply; if the schema requires a field the description
  is silent on, choose the most conventional default for that field's name/type.
- Respect enums exactly. Respect types exactly. Respect required fields.

Additional instructions (may be empty):
{{instructions}}

Description of the desired configuration:
{{intent}}
```

Templates are just files; `PromptTemplate.Render` is a trivial `{{var}}`
substitution — no logic engine, on purpose. If someone wants Handlebars they can
subclass. (Keeping the template engine dumb is itself a small effort-signal: it
says we thought about the attack surface of "user prompt injection into a config
compiler" and chose the boring, auditable thing.)

---

## 7. Public API (library mode)

```csharp
// One-liner facade — reads source + lock, generates if needed, returns typed object.
ServerConfig cfg = await Jail.LoadAsync<ServerConfig>("server.jail");

// With options
var options = new JailOptions
{
    Provider     = new OpenRouterProvider(apiKey),   // IChatProvider
    Model        = "anthropic/claude-sonnet-5",
    Template     = BuiltInTemplates.Default,
    Instructions = "Prefer eu-west-1 unless told otherwise.",
    CachePolicy  = CachePolicy.Frozen,
};
ServerConfig cfg2 = await Jail.LoadAsync<ServerConfig>("server.jail", options);

// Lower-level: explicit build, get metadata back
JailResult<ServerConfig> result = await new JailCompiler(options)
    .BuildAsync<ServerConfig>(sourcePath: "server.jail");
Console.WriteLine($"cache {(result.CacheHit ? "hit" : "miss")}, {result.TokensUsed} tokens");
```

`IChatProvider` — the entire seam to the outside world:

```csharp
public interface IChatProvider
{
    /// <summary>Complete a chat request, optionally constrained to a JSON Schema.</summary>
    Task<ChatCompletion> CompleteAsync(ChatRequest request, CancellationToken ct = default);
}

public sealed record ChatRequest(
    string Model,
    IReadOnlyList<ChatMessage> Messages,
    JsonElement? ResponseSchema = null,   // structured-output grounding when supported
    double Temperature = 0);

public sealed record ChatCompletion(string Content, int? PromptTokens, int? CompletionTokens);
```

This is what makes the whole thing testable: `Jail.Core.Tests` ships a
`FakeChatProvider` that returns canned JSON, so the pipeline (reflect → prompt →
validate → lock) is exercised end-to-end with no network and no key.

---

## 8. CLI mode

Thin shell over the library. `System.CommandLine`.

```
jail build   <file.jail> --type <asm::Type> [--model …] [--template …] [--note …]
jail freeze  <file.jail>            # build with Regenerate, then verify Frozen loads
jail check   <file.jail>            # verify lock matches current inputs; exit 1 on drift
jail clean   [glob]                 # delete .jail.lock files
jail explain <file.jail>            # print the exact prompt that WOULD be sent (dry run, 0 tokens)
```

- `--type` resolves a type from a referenced assembly. (In library use you have the
  `T`; from the CLI we need a locator. v1: assembly-qualified name + `--assembly` path.)
- `jail explain` is a deliberate transparency feature — you can see exactly what the
  model is told. Good for the "we take this seriously" bit, genuinely useful for debugging.
- `jail check` is the CI gate: run it to assert nobody edited a `.jail` without regenerating.
- API key via `OPENROUTER_API_KEY` env var; never a flag (don't put keys in shell history).

Exit codes: `0` ok, `1` drift/validation failure, `2` usage error, `3` provider error.

---

## 9. Configuration & secrets

| Setting | Source (precedence low→high) |
|---------|------------------------------|
| API key | `OPENROUTER_API_KEY` env var only |
| Model | `JailOptions.Model` → `jail.config.json` → CLI `--model` |
| Default template | `jail.config.json` → CLI `--template` |
| Base URL | defaults to `https://openrouter.ai/api/v1`, overridable for proxies/self-host |

Optional repo-root `jail.config.json` sets project defaults (model, template,
cache policy) so individual call sites stay clean.

---

## 10. Repository layout & meta

```
jail/
├── design-v1.md              # this document
├── README.md                 # badges, the pitch, quickstart
├── LICENSE                   # MIT
├── .gitignore
├── global.json               # pin .NET 10 SDK
├── Directory.Build.props      # shared build props, nullable, langversion
├── Jail.sln
├── src/Jail.Core/
├── src/Jail.Cli/
├── tests/Jail.Core.Tests/
├── prompts/                  # shipped .jailprompt templates
│   ├── default.jailprompt
│   ├── strict.jailprompt
│   └── creative.jailprompt
├── examples/
│   └── server.jail (+ .jail.lock)
└── .github/workflows/build.yml
```

### README badges (the mandatory sophistication theater)
- CI build status (GitHub Actions)
- NuGet version + downloads (`Jail.Core`, `Jail`)
- .NET 10 target
- License: MIT
- "Powered by an LLM 🙃" novelty badge (shields.io custom)
- Optionally: code coverage

### CI (`build.yml`)
- Matrix: `ubuntu-latest`, `windows-latest`
- `dotnet restore` → `build -warnaserror` → `test`
- **No API key in CI.** Tests use `FakeChatProvider`; the network path is never
  exercised in CI. This is both correct (deterministic, free) and on-theme
  (the lockfile means CI never needs the model).
- On tag `v*`: `dotnet pack` + push to NuGet (later; stubbed in v1).

---

## 11. Testing strategy

Everything deterministic is unit-tested; the model is faked.

| Suite | What it proves |
|-------|----------------|
| `JsonSchemaGeneratorTests` | STJ attributes, enums, nesting, required-ness map to the right schema |
| `FingerprintTests` | Same inputs → same hash; any input change → different hash; key order irrelevant |
| `PromptTemplateTests` | `{{var}}` substitution, missing var handling, built-in template ids |
| `JailCompilerTests` | Full pipeline with `FakeChatProvider`: cache miss writes lock, cache hit spends 0 calls, drift regenerates, `Frozen` throws on drift |
| `JailLockTests` | Round-trip serialize/deserialize, version handling |

Optional, **not** in CI: a `[Trait("live", "true")]` suite that hits OpenRouter,
run manually with a key, to sanity-check real models. Skipped by default.

---

## 12. Portability contract (for `jail-py`, `jail-rs`, …)

The joke scales if other languages can read the same lockfiles. The language-neutral
spec is:

1. **`.jail`** — UTF-8 plain text. No structure. Leading `#` lines are comments,
   stripped before hashing.
2. **Lockfile schema** — the JSON in §5, `version: 1`. `sourceHash`/`schemaHash`
   are `sha256` over canonicalized bytes (defined canonicalization: LF newlines,
   trailing-newline-trimmed source; RFC 8785 JCS for the schema).
3. **Fingerprint algorithm** — §5, byte-exact so a lock generated by `jail-cs` is a
   cache hit for `jail-py`.
4. **Template id** — `name@version`; built-in template *text* is part of the spec repo
   so ids mean the same thing everywhere.
5. **Provider interface** — each impl provides its own; only the *request contract*
   (model, messages, optional response schema, temperature) is specified.

A companion `SPEC.md` will formalize this once v1 ships. The C# impl is the
reference.

---

## 13. Risks, honestly

| Risk | Mitigation |
|------|------------|
| Non-determinism scares people | Lockfile + `temperature: 0` + `Frozen` in CI. The model runs once, at author time. |
| Prompt injection via `.jail` prose | Schema-constrained output + post-validation. Worst case is a build error, never arbitrary code. Templates are dumb substitution, no eval. |
| Model returns invalid JSON | Structured outputs where supported; validate + fail (G6) where not. Configurable retry (N attempts) before erroring. |
| "This is a bad idea" | Correct. It's a joke. But it's a *well-engineered* joke, which is the point. |
| Cost | Zero on cache hits; only author-time generation costs tokens; CI is free. |

---

## 14. v1 milestones

1. **Core** — schema gen + fingerprint + lockfile + template render + `FakeChatProvider`, all unit-tested. (No network yet.)
2. **Provider** — `OpenRouterProvider` implementing `IChatProvider`, with structured-output support.
3. **Facade + CLI** — `Jail.LoadAsync<T>`, then `jail build/check/explain/freeze/clean`.
4. **Meta** — README+badges, CI green, MIT license, one worked `examples/` end to end.
5. **Later** — NuGet publish, `SPEC.md`, a second-language proof-of-concept.

The order matters: steps 1 and 4 are the ones that sell the joke (tests pass, CI
is green, badges are real) and neither requires spending a cent on an LLM.
```
