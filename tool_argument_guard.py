"""Prüft Tool-Argumente gegen das deklarierte ``inputSchema``, bevor verbunden wird.

Die MCP-Spec verlangt, dass Server alle Tool-Eingaben validieren; Framework-Seiten
tun das nicht überall (siehe Digest Runde 4: Hermes-PR 93478, agent-framework #7588).
Isaac reichte ``args`` ungeprüft an ``client.invoke_tool`` weiter. Dieser Guard prüft
lokal, ohne Modellaufruf und **ohne Koerzierung**: ``"4096"`` bleibt ein String und
fällt gegen ``integer`` durch, statt still umgewandelt zu werden.

Geprüft wird mit ``jsonschema`` statt mit einer selbst gepflegten Teilmenge — damit
gelten auch ``oneOf``/``anyOf``/``$ref``, ohne dass Keyword-Logik hier nachgezogen
werden muss. ``check_schema()`` prüft das Server-Schema gegen das Meta-Schema: ein
Tippfehler im ``type`` schlägt dadurch fehl (fail closed) statt still durchzugehen.
``format`` wird nicht erzwungen (kein FormatChecker), ``$ref`` auf fremde Dokumente
ist nicht auflösbar und blockiert.
"""

from __future__ import annotations

from typing import Any

from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for


def validate_arguments(schema: Any, value: Any) -> list[str]:
    """Liste der Verstöße; leer heißt gültig."""
    if not isinstance(schema, dict):
        return []
    try:
        validator_cls = validator_for(schema)
        validator_cls.check_schema(schema)
        errors = list(validator_cls(schema).iter_errors(value))
    except SchemaError as exc:
        return [f"$: schema not checkable: {exc.message}"]
    except Exception as exc:  # unbekannter $ref, Rekursionstiefe, defektes Schema
        return [f"$: schema not checkable: {exc}"]
    return [f"{error.json_path}: {error.message}" for error in errors]


def declared_schema(bridge: dict[str, Any] | None, tool_name: str) -> dict[str, Any] | None:
    """``inputSchema`` des Werkzeugs aus dem Bridge-Ergebnis, falls vorhanden."""
    for tool in (bridge or {}).get("tools") or []:
        if not isinstance(tool, dict):
            continue
        if str(tool.get("name") or "") != str(tool_name or ""):
            continue
        schema = tool.get("inputSchema")
        return schema if isinstance(schema, dict) else None
    return None


def check_tool_call(
    bridge: dict[str, Any] | None,
    tool_name: str,
    arguments: Any,
) -> list[str]:
    """Verstöße für einen Aufruf; ohne deklariertes Schema wird nichts behauptet."""
    schema = declared_schema(bridge, tool_name)
    if schema is None:
        return []
    return validate_arguments(schema, arguments)
