from fakes import ServerConfig

from jail.schema import generate_schema


def test_honors_json_name_and_field_names():
    schema = generate_schema(ServerConfig)
    props = schema["properties"]
    assert "service_name" in props
    assert "max_connections" in props
    assert "gzip_enabled" in props
    assert "ServiceName" not in props


def test_enums_become_string_enum():
    schema = generate_schema(ServerConfig)
    log_level = schema["properties"]["log_level"]
    assert log_level["type"] == "string"
    assert "Info" in log_level["enum"]
    assert "Error" in log_level["enum"]


def test_required_fields():
    schema = generate_schema(ServerConfig)
    required = schema["required"]
    assert "port" in required
    assert "gzip_enabled" in required


def test_rejects_extra_keys_via_additional_properties():
    schema = generate_schema(ServerConfig)
    assert schema["additionalProperties"] is False


def test_schema_declares_draft():
    schema = generate_schema(ServerConfig)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
