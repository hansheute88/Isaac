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

Das Schema kommt vom fremden Server, und ``jsonschema`` wertet ``pattern``/
``patternProperties`` mit ``re.search`` aus — ohne Zeitgrenze. ``^(a+)+$`` gegen
``"aaaa…!"`` backtrackt exponentiell, ein bösartiges Schema könnte den Kernel also
genau in dem Guard blockieren, der ihn schützen soll. Schemata mit Regex-Schlüsseln
werden deshalb in einem Kindprozess mit Wall-Clock-Budget ausgewertet; bei Ablauf
wird der Prozess beendet und der Aufruf blockiert (fail closed). Schemata ohne Regex
laufen unverändert in-process.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for

#: Wall-Clock-Budget für die Auswertung eines Schemas mit Regex-Schlüsseln.
PATTERN_BUDGET_SECONDS = 1.5
#: Override für Tests; ohne gesetzten Wert gilt ``PATTERN_BUDGET_SECONDS``.
PATTERN_BUDGET_ENV = "ISAAC_TOOL_GUARD_PATTERN_BUDGET"

_NOT_SCHEMAS = frozenset({"default", "examples", "enum", "const"})

_CHILD = (
    "import json, sys\n"
    "from tool_argument_guard import _validate\n"
    "request = json.load(sys.stdin)\n"
    "sys.stdout.write(json.dumps(_validate(request['schema'], request['value'])))\n"
)


def has_regex_keywords(schema: Any) -> bool:
    """Ob im Schema irgendwo ein ``pattern``/``patternProperties`` ausgewertet würde."""
    pending = [schema]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "pattern" and isinstance(value, str):
                    return True
                if key == "patternProperties" and value:
                    return True
                if key not in _NOT_SCHEMAS:
                    pending.append(value)
        elif isinstance(node, list):
            pending.extend(node)
    return False


def _budget() -> float:
    raw = os.environ.get(PATTERN_BUDGET_ENV)
    if not raw:
        return PATTERN_BUDGET_SECONDS
    try:
        return max(0.0, float(raw))
    except ValueError:
        return PATTERN_BUDGET_SECONDS


def _validate(schema: Any, value: Any) -> list[str]:
    """In-Prozess-Auswertung — nur über ``validate_arguments()`` aufrufen (Budget)."""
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


def _validate_supervised(schema: Any, value: Any, budget: float) -> list[str]:
    """Auswertung im Kindprozess; bei Budget-Ablauf wird er beendet und der Aufruf blockiert."""
    try:
        request = json.dumps({"schema": schema, "value": value})
    except (TypeError, ValueError) as exc:
        return [f"$: schema not checkable: arguments not serialisable: {exc}"]
    try:
        finished = subprocess.run(
            [sys.executable, "-c", _CHILD],
            input=request,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=budget,
            cwd=os.path.dirname(os.path.abspath(__file__)),
        )
    except subprocess.TimeoutExpired:
        return [f"$: schema not checkable: pattern check exceeded {budget:g}s budget"]
    except OSError as exc:
        return [f"$: schema not checkable: {exc}"]
    try:
        verdict = json.loads(finished.stdout)
    except ValueError:
        return ["$: schema not checkable: guard process returned no verdict"]
    if not isinstance(verdict, list):
        return ["$: schema not checkable: guard process returned no verdict"]
    return [str(item) for item in verdict]


def validate_arguments(schema: Any, value: Any) -> list[str]:
    """Liste der Verstöße; leer heißt gültig."""
    if not isinstance(schema, dict):
        return []
    if has_regex_keywords(schema):
        return _validate_supervised(schema, value, _budget())
    return _validate(schema, value)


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
