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

Der Kindprozess wird **warmgehalten** und nach einem Budget-Ablauf ersetzt: ein
Prozessstart plus ``jsonschema``-Import kostete ~375 ms pro Aufruf, das verschob die
Kosten nur vom Regex-Angriff auf den Normalbetrieb. Der Elternprozess hält den
Prozess über ``subprocess.Popen`` mit Zeilen-Protokoll am Leben und misst die Zeit
selbst (``select`` bis zum Deadline), nicht der Kindprozess — das Budget bleibt also
eine harte Grenze, die ein blockierender Kindprozess nicht umgehen kann. Kompilierte
Validatoren werden pro Schema zwischengespeichert (``_VALIDATOR_CACHE_LIMIT``), weil
``check_schema`` und der Validator-Aufbau pro Aufruf sonst erneut anfallen. Der
Bootstrap (Interpreterstart, Import, Warm-up) wird nicht dem Aufruf-Budget
angelastet; Auswertungen laufen unter ``_WORKER_LOCK`` seriell. ``warm_worker()``
startet den Prozess bereits beim Kernelstart, damit auch der erste Tool-Aufruf den
Warmpfad trifft und nicht die ~320 ms Kaltstart zahlt. Der Kernel nimmt dafür
``warm_worker_async()``: der Start läuft in einem Daemon-Thread neben dem übrigen
Boot, damit er den Kernelstart nicht um die Startkosten verlängert.

Ein Schema, das sein Budget einmal gerissen hat, wird als unprüfbar vorgemerkt
(``_UNCHECKABLE_CACHE_LIMIT``) und danach **sofort** blockiert. Ohne diese Vormerkung
zahlt jeder weitere Aufruf desselben Schemas erneut das volle Budget plus einen
Worker-Neustart — die Bremse würde zum Dauerzustand, obwohl ein Angreifer nur einmal
treffen muss. Die Vormerkung gilt pro Schema und nicht pro Argumentwert: ein Muster,
das einmal übergelaufen ist, bleibt übergelaufen, und ein Wert, der zufällig schnell
durchläuft, darf die Blockade nicht wieder öffnen.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import select
import subprocess
import sys
import threading
import time
from typing import Any

from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for

#: Wall-Clock-Budget für die Auswertung eines Schemas mit Regex-Schlüsseln.
PATTERN_BUDGET_SECONDS = 1.5
#: Override für Tests; ohne gesetzten Wert gilt ``PATTERN_BUDGET_SECONDS``.
PATTERN_BUDGET_ENV = "ISAAC_TOOL_GUARD_PATTERN_BUDGET"
#: Obergrenze für den Schema-Cache (ein Eintrag pro deklariertem Schema).
_VALIDATOR_CACHE_LIMIT = 64
#: Obergrenze für Schemata, die ihr Auswertungs-Budget bereits gerissen haben.
_UNCHECKABLE_CACHE_LIMIT = 64
#: Zeit für Start und Warm-up des Kindprozesses — nicht Teil des Aufruf-Budgets.
_WORKER_STARTUP_SECONDS = 10.0

_NOT_SCHEMAS = frozenset({"default", "examples", "enum", "const"})

_PING = b'{"schema": {"type": "integer"}, "value": 1}\n'

#: Der Worker liest eine JSON-Zeile, prüft und schreibt eine JSON-Zeile zurück.
_WORKER = (
    "import json, os, sys\n"
    "from tool_argument_guard import _validate\n"
    "parent = os.getppid()\n"
    "for line in sys.stdin:\n"
    "    if os.getppid() != parent:\n"
    "        break\n"
    "    line = line.strip()\n"
    "    if not line:\n"
    "        continue\n"
    "    request = json.loads(line)\n"
    "    verdict = _validate(request['schema'], request['value'])\n"
    "    sys.stdout.write(json.dumps(verdict) + '\\n')\n"
    "    sys.stdout.flush()\n"
)

_WORKER_LOCK = threading.Lock()
_worker: subprocess.Popen[bytes] | None = None

_compiled: dict[str, tuple[Any, str | None]] = {}
_compiled_lock = threading.Lock()

_uncheckable: dict[str, str] = {}
_uncheckable_lock = threading.Lock()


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


def _cache_key(schema: Any) -> str:
    try:
        return json.dumps(schema, sort_keys=True)
    except (TypeError, ValueError):
        return ""


def _compiled_validator(schema: dict[str, Any]) -> tuple[Any, str | None]:
    """Kompilierter Validator für ein Schema plus Meldung, falls es unbrauchbar ist."""
    key = _cache_key(schema)
    if key:
        with _compiled_lock:
            hit = _compiled.get(key)
        if hit is not None:
            return hit
    try:
        validator_cls = validator_for(schema)
        validator_cls.check_schema(schema)
        compiled = (validator_cls(schema), None)
    except SchemaError as exc:
        return (None, f"$: schema not checkable: {exc.message}")
    except Exception as exc:  # unbekannter $ref, Rekursionstiefe, defektes Schema
        return (None, f"$: schema not checkable: {exc}")
    if key:
        with _compiled_lock:
            if len(_compiled) < _VALIDATOR_CACHE_LIMIT:
                _compiled[key] = compiled
    return compiled


def _uncheckable_failure(schema: Any) -> str | None:
    """Blockmeldung, falls dieses Schema schon einmal sein Budget gerissen hat."""
    with _uncheckable_lock:
        if not _uncheckable:
            return None
        key = _cache_key(schema)
        if not key:
            return None
        return _uncheckable.get(key)


def _remember_uncheckable(schema: Any, failure: str) -> None:
    """Schema als unprüfbar merken, damit der nächste Aufruf kein Budget mehr zahlt."""
    key = _cache_key(schema)
    if not key:
        return
    with _uncheckable_lock:
        if key not in _uncheckable and len(_uncheckable) >= _UNCHECKABLE_CACHE_LIMIT:
            _uncheckable.pop(next(iter(_uncheckable)), None)
        _uncheckable[key] = failure


def _validate(schema: Any, value: Any) -> list[str]:
    """In-Prozess-Auswertung — nur über ``validate_arguments()`` aufrufen (Budget)."""
    if not isinstance(schema, dict):
        return []
    validator, failure = _compiled_validator(schema)
    if failure:
        return [failure]
    try:
        errors = list(validator.iter_errors(value))
    except Exception as exc:  # Rekursionstiefe oder Schema, das erst zur Laufzeit bricht
        return [f"$: schema not checkable: {exc}"]
    return [f"{error.json_path}: {error.message}" for error in errors]


def _worker_stop() -> None:
    """Kindprozess beenden und vergessen; der nächste Aufruf startet einen neuen."""
    global _worker
    process, _worker = _worker, None
    if process is None:
        return
    try:
        process.kill()
    except OSError:
        pass
    try:
        process.wait(timeout=1)
    except Exception:  # bereits beendet oder wait nicht möglich
        pass
    for stream in (process.stdin, process.stdout):
        if stream is None:
            continue
        try:
            stream.close()
        except Exception:  # Pipe bereits geschlossen
            pass


atexit.register(_worker_stop)


def _worker_start() -> subprocess.Popen[bytes]:
    """Frischen Kindprozess starten und bis zum Warm-up prüfen (fail closed)."""
    process = subprocess.Popen(
        [sys.executable, "-c", _WORKER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )
    verdict, problem = _exchange(process, _PING, _WORKER_STARTUP_SECONDS)
    if problem or verdict:
        try:
            process.kill()
            process.wait(timeout=1)
        except Exception:
            pass
        raise OSError(problem or "; ".join(verdict or []))
    return process


def _exchange(
    process: subprocess.Popen[bytes],
    request: bytes,
    budget: float,
) -> tuple[list[str] | None, str]:
    """Eine Zeile schreiben und die Antwortzeile innerhalb des Budgets lesen.

    Rückgabe: (Verstöße, "") bei Erfolg, sonst (None, Problem). Das Budget wird hier
    im Elternprozess gemessen; ein blockierender Worker kann es nicht überschreiten.
    """
    try:
        process.stdin.write(request)
        process.stdin.flush()
    except (BrokenPipeError, OSError):
        return None, "guard process died"
    deadline = time.monotonic() + budget
    fd = process.stdout.fileno()
    buffered = b""
    while not buffered.endswith(b"\n"):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None, "timeout"
        try:
            ready, _, _ = select.select([fd], [], [], remaining)
        except (OSError, ValueError):
            return None, "guard process died"
        if not ready:
            return None, "timeout"
        try:
            data = os.read(fd, 65536)
        except OSError:
            return None, "guard process died"
        if not data:
            return None, "guard process died"
        buffered += data
    try:
        verdict = json.loads(buffered)
    except ValueError:
        return None, "guard process returned no verdict"
    if not isinstance(verdict, list):
        return None, "guard process returned no verdict"
    return [str(item) for item in verdict], ""


def _validate_supervised(schema: Any, value: Any, budget: float) -> list[str]:
    """Auswertung im warmen Kindprozess; bei Budget-Ablauf wird er beendet und der Aufruf blockiert."""
    global _worker
    try:
        request = (json.dumps({"schema": schema, "value": value}) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        return [f"$: schema not checkable: arguments not serialisable: {exc}"]
    with _WORKER_LOCK:
        if _worker is None or _worker.poll() is not None:
            _worker_stop()
            try:
                _worker = _worker_start()
            except OSError as exc:
                return [f"$: schema not checkable: {exc}"]
        verdict, problem = _exchange(_worker, request, budget)
        if problem == "timeout":
            failure = f"$: schema not checkable: pattern check exceeded {budget:g}s budget"
            _remember_uncheckable(schema, failure)
            _worker_stop()
            return [failure]
        if problem:
            _worker_stop()
            return [f"$: schema not checkable: {problem}"]
        return verdict or []


def warm_worker() -> bool:
    """Guard-Worker vorab starten, damit der erste Regex-Aufruf keinen Kaltstart zahlt.

    ``True`` heißt, dass danach ein laufender Worker bereitsteht. Fehler werden nicht
    geworfen: ein misslungener Vorwärmversuch darf den Kernelstart nicht verhindern —
    der nächste Aufruf startet dann selbst und blockiert dort wie bisher (fail closed).
    """
    global _worker
    with _WORKER_LOCK:
        if _worker is not None and _worker.poll() is None:
            return True
        _worker_stop()
        try:
            _worker = _worker_start()
        except OSError:
            return False
        return True


def warm_worker_async() -> threading.Thread:
    """Startet ``warm_worker()`` in einem Daemon-Thread und kehrt sofort zurück.

    Der Kernel ruft das beim Start auf: der Boot wartet nicht auf die ~350 ms
    Prozessstart. Ein Tool-Aufruf, der den Thread überholt, wartet an ``_WORKER_LOCK``
    höchstens so lange wie dieser Start und trifft danach denselben Warmpfad; ein
    zweiter Prozess entsteht dabei nicht.
    """

    def _start_and_log() -> None:
        started = time.perf_counter()
        ready = warm_worker()
        logging.getLogger("Isaac").info(
            "Tool-Argument-Guard %s (%.0f ms)",
            "vorgewärmt" if ready else "nicht vorgewärmt",
            (time.perf_counter() - started) * 1000.0,
        )

    thread = threading.Thread(target=_start_and_log, name="isaac-guard-warmup", daemon=True)
    thread.start()
    return thread


def validate_arguments(schema: Any, value: Any) -> list[str]:
    """Liste der Verstöße; leer heißt gültig."""
    if not isinstance(schema, dict):
        return []
    blocked = _uncheckable_failure(schema)
    if blocked is not None:
        return [blocked]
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
