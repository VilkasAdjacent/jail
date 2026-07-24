from jail.prompts import BuiltInTemplates, PromptContext, PromptTemplate


def test_substitutes_all_injection_points():
    t = PromptTemplate("t@1", "S={{schema}} I={{intent}} T={{typeName}} X={{instructions}}")
    rendered = t.render(PromptContext("SCHEMA", "INTENT", "My.Type", "NOTE"))
    assert rendered == "S=SCHEMA I=INTENT T=My.Type X=NOTE"


def test_missing_instructions_renders_empty():
    t = PromptTemplate("t@1", "[{{instructions}}]")
    assert t.render(PromptContext("s", "i", "T")) == "[]"


def test_builtin_ids_are_stable():
    assert BuiltInTemplates.Default.id == "default@1"
    assert BuiltInTemplates.by_id("strict@1").id == "strict@1"
    assert BuiltInTemplates.Creative.temperature == 0.4
