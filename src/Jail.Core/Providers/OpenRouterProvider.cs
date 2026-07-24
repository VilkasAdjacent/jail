using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Jail.Core.Providers;

/// <summary>
/// Default <see cref="IChatProvider"/> backed by the OpenRouter chat-completions API.
/// Passes a JSON Schema via <c>response_format</c> so models that support structured
/// outputs cannot return non-conforming JSON. The key comes from the caller — never
/// from a flag or the environment inside this class.
/// </summary>
public sealed class OpenRouterProvider : IChatProvider
{
    private readonly HttpClient _http;

    public OpenRouterProvider(string apiKey, HttpClient? http = null, string baseUrl = "https://openrouter.ai/api/v1")
    {
        _http = http ?? new HttpClient();
        _http.BaseAddress = new Uri(baseUrl.TrimEnd('/') + "/");
        _http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
    }

    public async Task<ChatCompletion> CompleteAsync(ChatRequest request, CancellationToken ct = default)
    {
        var messages = new JsonArray();
        foreach (var m in request.Messages)
            messages.Add(new JsonObject { ["role"] = m.Role.ToString().ToLowerInvariant(), ["content"] = m.Content });

        var body = new JsonObject
        {
            ["model"] = request.Model,
            ["temperature"] = request.Temperature,
            ["messages"] = messages,
        };

        if (request.ResponseSchema is { } schema)
        {
            body["response_format"] = new JsonObject
            {
                ["type"] = "json_schema",
                ["json_schema"] = new JsonObject
                {
                    ["name"] = "jail_config",
                    ["strict"] = true,
                    ["schema"] = JsonNode.Parse(schema.GetRawText()),
                },
            };
        }

        using var response = await _http.PostAsJsonAsync("chat/completions", body, ct);
        response.EnsureSuccessStatusCode();

        var json = await response.Content.ReadFromJsonAsync<JsonNode>(ct)
                   ?? throw new InvalidOperationException("Empty response from OpenRouter.");

        var content = json["choices"]?[0]?["message"]?["content"]?.GetValue<string>()
                      ?? throw new InvalidOperationException("No content in OpenRouter response.");

        var usage = json["usage"];
        return new ChatCompletion(
            content,
            PromptTokens: (int?)usage?["prompt_tokens"],
            CompletionTokens: (int?)usage?["completion_tokens"]);
    }
}
