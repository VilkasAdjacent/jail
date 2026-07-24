using Jail.Core.Prompts;
using Xunit;

namespace Jail.Core.Tests;

public class PromptTemplateTests
{
    [Fact]
    public void Substitutes_All_Injection_Points()
    {
        var t = new PromptTemplate("t@1", "S={{schema}} I={{intent}} T={{typeName}} X={{instructions}}");
        var rendered = t.Render(new PromptContext("SCHEMA", "INTENT", "My.Type", "NOTE"));
        Assert.Equal("S=SCHEMA I=INTENT T=My.Type X=NOTE", rendered);
    }

    [Fact]
    public void Missing_Instructions_Renders_Empty()
    {
        var t = new PromptTemplate("t@1", "[{{instructions}}]");
        Assert.Equal("[]", t.Render(new PromptContext("s", "i", "T")));
    }

    [Fact]
    public void BuiltIn_Ids_Are_Stable()
    {
        Assert.Equal("default@1", BuiltInTemplates.Default.Id);
        Assert.Equal("strict@1", BuiltInTemplates.ById("strict@1").Id);
        Assert.Equal(0.4, BuiltInTemplates.Creative.Temperature);
    }
}
