<h1 align="center">🔒 JAIL for Python</h1>
<p align="center"><em>Just AI, Lol</em> — the Python port of a config format with no syntax.</p>

---

You write the config you want in **plain English**. At build time JAIL hands a
language model the *actual target type* — a `@dataclass`, reflected into a JSON
Schema — and makes it emit JSON that materializes into it. The result is pinned in a
**lockfile**, so your builds are deterministic and your CI never rolls dice.

```text
# server.jail
A web server on the standard HTTPS port, bound to all interfaces.
Log at info level. Allow up to 200 concurrent connections. Enable gzip.
Service name "checkout-api", region eu-west-1.
```

```python
from dataclasses import dataclass
import enum
import jail

class LogLevel(enum.Enum):
    Trace = "Trace"; Debug = "Debug"; Info = "Info"; Warn = "Warn"; Error = "Error"

@dataclass
class ServerConfig:
    service_name: str
    port: int
    log_level: LogLevel
    max_connections: int
    region: str
    gzip_enabled: bool

cfg = jail.load(ServerConfig, "server.jail")
# cfg.port == 443, cfg.log_level is LogLevel.Info, cfg.max_connections == 200 ...
```

## How it works

1. Reflect your dataclass into a JSON Schema (honoring field `metadata`).
2. Render a prompt template with the schema + your prose + any extra instructions.
3. If the lockfile's **fingerprint** still matches → return cached JSON, **0 tokens**.
4. Otherwise ask the model (OpenRouter by default), validate the JSON by materializing
   it into your type, and write the lockfile.
5. Return a strongly-typed object.

Commit your `.jail.lock` files. In CI you run `CachePolicy.FROZEN` — the model is
never called, the committed JSON is used, and the build is deterministic and free.

## Install

```
pip install -e python        # from the repo root, or
cd python && pip install -e .
```

The core is **standard-library only** — it builds and tests with no key and no
network. The bundled `OpenRouterProvider` uses `urllib` from the stdlib too.

## Library API

```python
import jail
from jail import JailOptions, CachePolicy, OpenRouterProvider, BuiltInTemplates

cfg = jail.load(ServerConfig, "server.jail")

# With options
options = JailOptions(
    provider=OpenRouterProvider(api_key),
    model="anthropic/claude-sonnet-5",
    template=BuiltInTemplates.Default,
    instructions="Prefer eu-west-1 unless told otherwise.",
    cache_policy=CachePolicy.FROZEN,
)
cfg = jail.load(ServerConfig, "server.jail", options)

# Lower-level: get metadata back
result = jail.build(ServerConfig, "server.jail", options)
print("cache", "hit" if result.cache_hit else "miss", result.tokens_used, "tokens")
```

`ChatProvider` is the entire seam to the outside world — implement `complete(request)`
to plug in any model. Tests inject a fake and exercise the whole pipeline with zero
network and zero tokens.

### Declaring the type

The Pythonic analogs of the `System.Text.Json` attributes are dataclass field
`metadata`:

| C# attribute | Python field metadata |
|---|---|
| `[JsonPropertyName("x")]` | `field(metadata={"json_name": "x"})` |
| `[Description("…")]` | `field(metadata={"description": "…"})` |
| `[JsonIgnore]` | `field(metadata={"ignore": True})` |

Enums map to `"enum": [member names]`; `Optional[X]` becomes nullable-and-not-required;
`list[X]` and `dict[str, V]` map to arrays and open objects.

## CLI

```
jail build   server.jail --type mypkg.config:ServerConfig
jail check   server.jail --type mypkg.config:ServerConfig   # CI gate: fail on drift
jail explain server.jail --type mypkg.config:ServerConfig   # print the exact prompt (0 tokens)
jail clean   '*.jail.lock'                                   # delete lockfiles
```

`--type` resolves a class from an importable module (`package.module:ClassName`), the
Python analog of the reference CLI's `--assembly`/`--type`. API key via
`OPENROUTER_API_KEY`, never a flag. Exit codes: `0` ok · `1` drift/validation · `2`
usage · `3` provider error.

Try it against the bundled example:

```
cd python
jail explain examples/server.jail --type examples.server_config:ServerConfig
```

## Tests

```
cd python && pytest
```

No key needed: the suite uses a `FakeChatProvider` and never touches the network — the
same story as the C# reference project.

## Portability with the C# reference

The fingerprint algorithm, canonicalization, template ids, and lockfile schema match
the reference (design-v1.md §5/§12), so within a language the lockfiles are fully
deterministic. **One honest caveat for *cross-language* cache sharing:** the reference
marks non-nullable *value types* as `required` (a .NET-ism), whereas this port uses the
Pythonic rule "required unless `Optional` or defaulted." For a type mixing string and
value-type fields the `required` set — and therefore the schema hash — can differ. A
formal `SPEC.md` (design-v1.md §12) would pin this down; until then, each language's
locks are self-consistent, which is what determinism actually needs.
