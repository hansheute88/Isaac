"""Prüft Tool-Argumente gegen das deklarierte ``inputSchema``, bevor ausgeführt wird.

Die MCP-Spec verlangt, dass Server alle Tool-Eingaben validieren; Framework-Seiten
tun das nicht überall (siehe Digest Runde 4: Hermes-PR 93478, agent-framework #7588).
Isaac reichte ``args`` ungeprüft an ``client.invoke_tool`` weiter. Dieser Guard prüft
lokal, ohne Modellaufruf und **ohne Koerzierung**: ``"4096"`` bleibt ein String und
fällt gegen ``integer`` durch, statt still umgewandelt zu werden.

Bewusst nur der Teil von JSON Schema, den Tool-Schemata tatsächlich nutzen.
Unbekannte ``type``-Werte werden abgelehnt (fail closed), nicht akzeptiert.
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_DEPTH = 32
_KNOWN_TYPES = {"string", "integer", "number", "boolean", "array", "object", "null"}


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _type_matches(expected: str, value: Any) -> bool:
    actual = _json_type(value)
    if expected == "number":
        return actual in ("integer", "number")
    return actual == expected


def _format_path(path: str, key: str) -> str:
    return f"{path}.{key}"


def validate_arguments(
    schema: Any,
    value: Any,
    *,
    path: str = "$",
    depth: int = 0,
) -> list[str]:
    """Liste der Verstöße; leer heißt gültig."""
    if not isinstance(schema, dict):
        return []
    if depth > MAX_DEPTH:
        return [f"{path}: schema nesting too deep"]

    expected = schema.get("type")
    if expected:
        options = [expected] if isinstance(expected, str) else list(expected)
        unknown = [opt for opt in options if opt not in _KNOWN_TYPES]
        if unknown:
            return [f"{path}: unknown schema type {unknown[0]!r}"]
        if not any(_type_matches(opt, value) for opt in options):
            return [f"{path}: expected {'/'.join(options)}, got {_json_type(value)}"]

    failures = _check_enum(schema, value, path)
    if isinstance(value, str):
        failures.extend(_check_string(schema, value, path))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        failures.extend(_check_number(schema, value, path))
    elif isinstance(value, list):
        failures.extend(_check_array(schema, value, path, depth))
    elif isinstance(value, dict):
        failures.extend(_check_object(schema, value, path, depth))
    return failures


def _check_enum(schema: dict[str, Any], value: Any, path: str) -> list[str]:
    failures: list[str] = []
    if "enum" in schema and value not in (schema.get("enum") or []):
        failures.append(f"{path}: must be one of {schema.get('enum')}")
    if "const" in schema and value != schema.get("const"):
        failures.append(f"{path}: must equal {schema.get('const')!r}")
    return failures


def _check_string(schema: dict[str, Any], value: str, path: str) -> list[str]:
    failures: list[str] = []
    min_len = schema.get("minLength")
    max_len = schema.get("maxLength")
    too_long = isinstance(max_len, int) and len(value) > max_len
    if isinstance(min_len, int) and len(value) < min_len:
        failures.append(f"{path}: shorter than {min_len}")
    if too_long:
        failures.append(f"{path}: longer than {max_len}")
    # Regex erst nach der Längenprüfung, damit kein Riesen-String hineinläuft.
    pattern = schema.get("pattern")
    if isinstance(pattern, str) and not too_long:
        try:
            if not re.search(pattern, value):
                failures.append(f"{path}: does not match {pattern}")
        except re.error:
            failures.append(f"{path}: schema pattern is invalid")
    return failures


def _check_number(schema: dict[str, Any], value: float, path: str) -> list[str]:
    failures: list[str] = []
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")
    exclusive_min = schema.get("exclusiveMinimum")
    exclusive_max = schema.get("exclusiveMaximum")
    if isinstance(minimum, (int, float)) and value < minimum:
        failures.append(f"{path}: below minimum {minimum}")
    if isinstance(maximum, (int, float)) and value > maximum:
        failures.append(f"{path}: above maximum {maximum}")
    if isinstance(exclusive_min, (int, float)) and value <= exclusive_min:
        failures.append(f"{path}: not greater than {exclusive_min}")
    if isinstance(exclusive_max, (int, float)) and value >= exclusive_max:
        failures.append(f"{path}: not less than {exclusive_max}")
    return failures


def _check_array(schema: dict[str, Any], value: list, path: str, depth: int) -> list[str]:
    failures: list[str] = []
    min_items = schema.get("minItems")
    max_items = schema.get("maxItems")
    if isinstance(min_items, int) and len(value) < min_items:
        failures.append(f"{path}: fewer than {min_items} items")
    if isinstance(max_items, int) and len(value) > max_items:
        failures.append(f"{path}: more than {max_items} items")
    if schema.get("uniqueItems"):
        seen: list[str] = []
        for item in value:
            marker = json.dumps(item, sort_keys=True, default=str)
            if marker in seen:
                failures.append(f"{path}: duplicate items")
                break
            seen.append(marker)
    items = schema.get("items")
    if isinstance(items, dict):
        for index, item in enumerate(value):
            failures.extend(validate_arguments(items, item, path=f"{path}[{index}]", depth=depth + 1))
    return failures


def _check_object(schema: dict[str, Any], value: dict, path: str, depth: int) -> list[str]:
    failures: list[str] = []
    for key in schema.get("required") or []:
        if key not in value:
            failures.append(f"{path}: missing required property {key!r}")
    properties = schema.get("properties") or {}
    for key, item in value.items():
        if key in properties:
            failures.extend(validate_arguments(properties[key], item, path=_format_path(path, key), depth=depth + 1))
        elif schema.get("additionalProperties") is False:
            failures.append(f"{path}: unknown property {key!r}")
    return failures


def declared_schema(bridge: dict[str, Any] | None, tool_name: str) -> dict[str, Any] | None:
    """``inputSchema`` des Werkzeugs aus dem Bridge-Ergebnis, falls vorhanden."""
    for tool in (bridge or {}).get("tools") or []:
        if not isinstance(tool, dict):
            continue
        if str(tool.get("name") or "") != str(tool_name or ""):
            continue
        schema = tool.get("inputSchema")
        if schema is None:
            schema = tool.get("input_schema")
        return schema if isinstance(schema, dict) else None
    return None


def check_tool_call(
    bridge: dict[str, Any] | None,
    tool_name: str,
    arguments: Any,
) -> dict[str, Any]:
    """Prüfergebnis für einen Aufruf: ohne deklariertes Schema wird nichts behauptet."""
    schema = declared_schema(bridge, tool_name)
    if schema is None:
        return {"checked": False, "schema_found": False, "failures": []}
    failures = validate_arguments(schema, arguments)
    return {"checked": True, "schema_found": True, "failures": failures}
