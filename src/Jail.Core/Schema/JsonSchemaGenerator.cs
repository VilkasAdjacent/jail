using System.Collections;
using System.ComponentModel;
using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace Jail.Core.Schema;

/// <summary>
/// Reflects a CLR type into a JSON Schema (draft 2020-12), honoring the
/// <c>System.Text.Json</c> attributes that also drive deserialization. The schema
/// is what grounds the model; STJ is what validates and materializes the result —
/// one source of truth for both.
/// </summary>
/// <remarks>
/// v1 scope: objects, primitives, enums, nullable, arrays/lists, and dictionaries.
/// Polymorphism and custom converters get best-effort treatment (see design-v1 §4).
/// </remarks>
public static class JsonSchemaGenerator
{
    public static JsonObject Generate(Type type, JsonNamingPolicy? namingPolicy = null)
    {
        var schema = BuildNode(type, namingPolicy, new HashSet<Type>());
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema";
        return schema;
    }

    private static JsonObject BuildNode(Type type, JsonNamingPolicy? naming, HashSet<Type> visiting)
    {
        type = Nullable.GetUnderlyingType(type) ?? type;

        if (type == typeof(string)) return new JsonObject { ["type"] = "string" };
        if (type == typeof(bool)) return new JsonObject { ["type"] = "boolean" };
        if (IsInteger(type)) return new JsonObject { ["type"] = "integer" };
        if (IsFloating(type)) return new JsonObject { ["type"] = "number" };
        if (type == typeof(DateTime) || type == typeof(DateTimeOffset) || type == typeof(Guid))
            return new JsonObject { ["type"] = "string" };

        if (type.IsEnum)
        {
            var members = new JsonArray();
            foreach (var name in Enum.GetNames(type)) members.Add(name);
            return new JsonObject { ["type"] = "string", ["enum"] = members };
        }

        if (TryGetDictionaryValueType(type, out var valueType))
        {
            return new JsonObject
            {
                ["type"] = "object",
                ["additionalProperties"] = BuildNode(valueType, naming, visiting),
            };
        }

        if (TryGetEnumerableElementType(type, out var elementType))
        {
            return new JsonObject
            {
                ["type"] = "array",
                ["items"] = BuildNode(elementType, naming, visiting),
            };
        }

        // Object.
        if (!visiting.Add(type))
            return new JsonObject { ["type"] = "object" }; // break cycles conservatively

        var properties = new JsonObject();
        var required = new JsonArray();

        foreach (var prop in type.GetProperties(BindingFlags.Public | BindingFlags.Instance))
        {
            if (!prop.CanRead) continue;
            if (prop.GetCustomAttribute<JsonIgnoreAttribute>() is not null) continue;

            var name = ResolvePropertyName(prop, naming);
            var node = BuildNode(prop.PropertyType, naming, visiting);

            if (prop.GetCustomAttribute<DescriptionAttribute>() is { } desc)
                node["description"] = desc.Description;

            properties[name] = node;

            if (IsRequired(prop))
                required.Add(name);
        }

        visiting.Remove(type);

        var obj = new JsonObject
        {
            ["type"] = "object",
            ["additionalProperties"] = false,
            ["properties"] = properties,
        };
        if (required.Count > 0) obj["required"] = required;
        return obj;
    }

    private static string ResolvePropertyName(PropertyInfo prop, JsonNamingPolicy? naming)
    {
        if (prop.GetCustomAttribute<JsonPropertyNameAttribute>() is { } jpn) return jpn.Name;
        return naming?.ConvertName(prop.Name) ?? prop.Name;
    }

    private static bool IsRequired(PropertyInfo prop)
    {
        if (prop.GetCustomAttribute<JsonRequiredAttribute>() is not null) return true;
        var t = prop.PropertyType;
        // Non-nullable value types are always present.
        return t.IsValueType && Nullable.GetUnderlyingType(t) is null;
    }

    private static bool IsInteger(Type t) =>
        t == typeof(byte) || t == typeof(sbyte) || t == typeof(short) || t == typeof(ushort) ||
        t == typeof(int) || t == typeof(uint) || t == typeof(long) || t == typeof(ulong);

    private static bool IsFloating(Type t) =>
        t == typeof(float) || t == typeof(double) || t == typeof(decimal);

    private static bool TryGetDictionaryValueType(Type type, out Type valueType)
    {
        foreach (var i in Interfaces(type))
        {
            if (i.IsGenericType && i.GetGenericTypeDefinition() == typeof(IDictionary<,>))
            {
                valueType = i.GetGenericArguments()[1];
                return true;
            }
        }
        valueType = typeof(object);
        return false;
    }

    private static bool TryGetEnumerableElementType(Type type, out Type elementType)
    {
        if (type == typeof(string)) { elementType = typeof(char); return false; }
        if (type.IsArray) { elementType = type.GetElementType()!; return true; }
        foreach (var i in Interfaces(type))
        {
            if (i.IsGenericType && i.GetGenericTypeDefinition() == typeof(IEnumerable<>))
            {
                elementType = i.GetGenericArguments()[0];
                return true;
            }
        }
        elementType = typeof(object);
        return false;
    }

    private static IEnumerable<Type> Interfaces(Type type)
    {
        if (type.IsInterface) yield return type;
        foreach (var i in type.GetInterfaces()) yield return i;
    }
}
