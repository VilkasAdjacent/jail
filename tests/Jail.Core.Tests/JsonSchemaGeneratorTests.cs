using Jail.Core.Schema;
using Xunit;

namespace Jail.Core.Tests;

public class JsonSchemaGeneratorTests
{
    [Fact]
    public void Honors_JsonPropertyName()
    {
        var schema = JsonSchemaGenerator.Generate(typeof(ServerConfig));
        var props = schema["properties"]!.AsObject();

        Assert.True(props.ContainsKey("service_name"));
        Assert.True(props.ContainsKey("max_connections"));
        Assert.False(props.ContainsKey("ServiceName"));
    }

    [Fact]
    public void Enums_Become_String_Enum()
    {
        var schema = JsonSchemaGenerator.Generate(typeof(ServerConfig));
        var logLevel = schema["properties"]!["log_level"]!.AsObject();

        Assert.Equal("string", logLevel["type"]!.GetValue<string>());
        var values = logLevel["enum"]!.AsArray().Select(n => n!.GetValue<string>()).ToArray();
        Assert.Contains("Info", values);
        Assert.Contains("Error", values);
    }

    [Fact]
    public void Value_Type_Properties_Are_Required()
    {
        var schema = JsonSchemaGenerator.Generate(typeof(ServerConfig));
        var required = schema["required"]!.AsArray().Select(n => n!.GetValue<string>()).ToArray();

        Assert.Contains("port", required);
        Assert.Contains("gzip_enabled", required);
    }

    [Fact]
    public void Rejects_Extra_Keys_Via_AdditionalProperties()
    {
        var schema = JsonSchemaGenerator.Generate(typeof(ServerConfig));
        Assert.False(schema["additionalProperties"]!.GetValue<bool>());
    }
}
