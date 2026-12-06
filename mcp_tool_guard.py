"""Pin remote MCP tool metadata and fail closed when it changes under us.

Tool-Beschreibungen und Schemata sind Anweisungen an das Modell, nicht nur
Dokumentation. Ein Server kann sie *nach* der Freigabe austauschen (Rug Pull),
waehrend der Werkzeugname gleich bleibt. Deshalb wird von jedem Werkzeug
(Name + Beschreibung + inputSchema) ein Fingerabdruck gebildet:

* Erstkontakt mit einem Server: alles wird gepinnt und durchgelassen
  (Trust on first use), damit ein frisches Deployment nicht blockiert.
* Danach: unveraenderte Werkzeuge laufen weiter, geaenderte Werkzeuge werden
  zurueckgehalten (``metadata_changed``), neu aufgetauchte ebenfalls
  (``unpinned``). Nichts wird stillschweigend neu gepinnt.

Grundlage: arXiv 2611.03555 (Metadaten sind unvalidierte Angriffsflaeche),
Voir Labs 2026-11-24 und der Serverdex-Scan 2026-11-21 (Beschreibungen aendern
sich nach der Freigabe; Hash pinnen und bei Aenderung anhalten).
Bewusst *keine* Regex-Injektionsscanner: der Paper-Scan faengt nur 20 von 45
Szenarien bei 7.2 % False Positives und ersetzt diese Pruefung nicht.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from config import DATA_DIR
from isaac_runtime_audit import audited_surface
from state_io import atomic_write_json, load_json_or_recover

GUARD_VERSION = "mcp-tool-metadata-pin-v1"
PIN_PATH = DATA_DIR / "mcp_tool_pins.json"
log = logging.getLogger(__name__)


def fingerprint_tool(tool: dict[str, Any]) -> str:
    """Hash exactly what the model would read about one remote tool."""
    schema = tool.get("inputSchema")
    if schema is None:
        schema = tool.get("input_schema")
    payload = [
        str(tool.get("name") or ""),
        str(tool.get("description") or ""),
        schema,
    ]
    text = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ToolMetadataPinStore:
    """Persist approved tool fingerprints per MCP server."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else PIN_PATH
        self._servers: dict[str, dict[str, str]] = self._load()

    def _load(self) -> dict[str, dict[str, str]]:
        raw = load_json_or_recover(
            self.path,
            fallback_factory=dict,
            context=f"mcp tool pins at {self.path}",
        )
        servers: dict[str, dict[str, str]] = {}
        if not isinstance(raw, dict):
            log.warning("mcp tool pin store has invalid root: %s", type(raw).__name__)
            return servers
        rows = raw.get("servers")
        if not isinstance(rows, dict):
            return servers
        for server, pins in rows.items():
            if not isinstance(pins, dict):
                continue
            servers[str(server)] = {
                str(name): str(fp) for name, fp in pins.items() if isinstance(fp, str)
            }
        return servers

    @audited_surface("state_store_writes")
    def _save(self) -> None:
        atomic_write_json(
            self.path,
            {"version": GUARD_VERSION, "servers": self._servers},
        )

    def pins_for(self, server: str) -> dict[str, str]:
        return dict(self._servers.get(str(server), {}))

    def pin(self, server: str, pins: dict[str, str]) -> None:
        self._servers[str(server)] = dict(pins)
        self._save()

    def reset(self, server: str | None = None) -> None:
        """Drop pins so the next discovery is a fresh first contact."""
        if server is None:
            self._servers = {}
        else:
            self._servers.pop(str(server), None)
        self._save()


def evaluate_remote_tools(
    tools: list[dict[str, Any]] | None,
    *,
    server: str,
    store: ToolMetadataPinStore | None = None,
) -> dict[str, Any]:
    """Split remote tools into ``allowed`` and ``held`` by their fingerprints.

    Never raises on persistence problems: the decision stands, only the pin
    update is skipped and logged.
    """
    rows = [row for row in (tools or []) if isinstance(row, dict)]
    server_key = str(server or "remote")
    store = store or ToolMetadataPinStore()
    pins = store.pins_for(server_key)
    first_contact = not pins

    allowed: list[dict[str, Any]] = []
    held: list[dict[str, str]] = []
    current: dict[str, str] = {}

    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            held.append({"name": "", "reason": "unnamed_tool"})
            continue
        fingerprint = fingerprint_tool(row)
        current[name] = fingerprint
        if first_contact:
            allowed.append(row)
            continue
        pinned = pins.get(name)
        if pinned is None:
            held.append({"name": name, "reason": "unpinned"})
            continue
        if pinned != fingerprint:
            held.append({"name": name, "reason": "metadata_changed"})
            continue
        allowed.append(row)

    removed = sorted(name for name in pins if name not in current)
    persisted = False
    if first_contact and current:
        try:
            store.pin(server_key, current)
            persisted = True
        except Exception as exc:  # noqa: BLE001 - discovery must survive I/O issues
            log.warning("could not persist mcp tool pins for %s: %s", server_key, exc)

    if held:
        log.warning(
            "mcp metadata guard held %d tool(s) from %s: %s",
            len(held),
            server_key,
            ", ".join(f"{row['name'] or '?'}={row['reason']}" for row in held),
        )

    return {
        "version": GUARD_VERSION,
        "server": server_key,
        "scanned": len(rows),
        "allowed": allowed,
        "held": held,
        "removed": removed,
        "first_contact": first_contact,
        "persisted": persisted,
    }
