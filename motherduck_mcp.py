"""MotherDuck MCP outbound adapter for Isaac.

Small, stdlib-only client for MotherDuck's remote Streamable-HTTP MCP server
(https://api.motherduck.com/mcp, JSON-RPC 2.0, stateless, protocol 2025-06-18).
It is deliberately separate from ``mcp_client.py`` (Isaac's own /api/mcp client).

Governance:
- Without ISAAC_MOTHERDUCK_TOKEN the integration stays disabled.
- Read-only tools are allowlisted by default (``READ_TOOLS``).
- Write tools require ISAAC_MCP_ALLOW_WRITE=1 in addition to the normal
  Privilege-Gate / MCP exposure policy in ``isaac_mcp``.
- The raw ``query`` tool is restricted to single read-only SELECT-like
  statements and gets a row limit applied.
- Responses are size-limited and timeouts are set.
- The token never appears in errors, logs, or audit details.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from audit import AuditLog
from result_contract import ensure_result_contract, error_result

log = logging.getLogger("Isaac.MotherDuck.MCP")

DEFAULT_MCP_URL = "https://api.motherduck.com/mcp"
PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "isaac-motherduck-client", "version": "1.0"}

DEFAULT_TIMEOUT_S = 20.0
DEFAULT_MAX_ROWS = 100
DEFAULT_MAX_CHARS = 8000

READ_TOOLS: frozenset[str] = frozenset({
    "query",
    "list_databases",
    "list_tables",
    "list_columns",
    "list_views",
    "list_macros",
    "search_catalog",
    "list_shares",
    "list_guides",
    "get_guide",
    "get_query_guide",
    "get_connection_info",
    "ask_docs_question",
})

WRITE_TOOLS: frozenset[str] = frozenset({
    "query_rw",
    "save_dive",
    "update_dive",
    "delete_dive",
    "create_flight",
    "update_flight",
    "delete_flight",
    "run_flight",
    "create_guide",
    "update_guide",
    "delete_guide",
    "grant_access",
    "revoke_access",
    "get_short_lived_token",
})


@dataclass(frozen=True)
class MotherDuckConfig:
    url: str = DEFAULT_MCP_URL
    token: str = ""
    allowed_tools: frozenset[str] | None = None
    allow_write: bool = False
    timeout_s: float = DEFAULT_TIMEOUT_S
    max_rows: int = DEFAULT_MAX_ROWS
    max_chars: int = DEFAULT_MAX_CHARS

    @property
    def enabled(self) -> bool:
        return bool(self.token)


def _truthy(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, str(default)).strip() or default)
    except ValueError:
        value = default
    return max(low, min(high, value))


def _float_env(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.getenv(name, str(default)).strip() or default)
    except ValueError:
        value = default
    return max(low, min(high, value))


def _allowed_tools_env() -> frozenset[str] | None:
    raw = os.getenv("ISAAC_MOTHERDUCK_ALLOWED_TOOLS", "").strip()
    if not raw:
        return None
    tools = frozenset(item.strip() for item in raw.split(",") if item.strip())
    return tools or None


def load_config() -> MotherDuckConfig:
    url = os.getenv("ISAAC_MOTHERDUCK_MCP_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL
    return MotherDuckConfig(
        url=url,
        token=os.getenv("ISAAC_MOTHERDUCK_TOKEN", "").strip(),
        allowed_tools=_allowed_tools_env(),
        allow_write=_truthy("ISAAC_MCP_ALLOW_WRITE", "0"),
        timeout_s=_float_env("ISAAC_MOTHERDUCK_TIMEOUT_S", DEFAULT_TIMEOUT_S, 3.0, 60.0),
        max_rows=_int_env("ISAAC_MOTHERDUCK_MAX_ROWS", DEFAULT_MAX_ROWS, 1, 1000),
        max_chars=_int_env("ISAAC_MOTHERDUCK_MAX_CHARS", DEFAULT_MAX_CHARS, 500, 50000),
    )


def enabled() -> bool:
    return load_config().enabled


def redact_secret(text: str, token: str) -> str:
    """Remove the token (and any Bearer form) from a message."""
    out = str(text or "")
    secret = (token or "").strip()
    if not secret:
        return out
    out = out.replace(secret, "[REDACTED]")
    out = out.replace(f"Bearer {secret}", "Bearer [REDACTED]")
    return out


# ── Read-only SQL guard ───────────────────────────────────────────────────────
_READ_PREFIXES = (
    "select",
    "with",
    "show",
    "describe",
    "desc",
    "explain",
    "summarize",
    "pivot",
    "unpivot",
    "from",
    "table",
    "values",
)
_FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|truncate|grant|revoke|"
    r"attach|detach|copy|export|import|call|pragma|set|use|install|load|"
    r"checkpoint|vacuum|merge|upsert|execute|prepare|begin|commit|rollback)\b",
    re.IGNORECASE,
)
_STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")
_LIMIT_CLAUSE = re.compile(r"\blimit\b", re.IGNORECASE)


def _strip_leading_comments(sql: str) -> str:
    text = sql.lstrip()
    while True:
        if text.startswith("--"):
            newline = text.find("\n")
            text = "" if newline == -1 else text[newline + 1 :].lstrip()
            continue
        if text.startswith("/*"):
            end = text.find("*/")
            text = "" if end == -1 else text[end + 2 :].lstrip()
            continue
        return text


def _mask_strings(sql: str) -> str:
    return _STRING_LITERAL.sub("''", sql)


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Allow only a single read-only SELECT-like statement."""
    text = _strip_leading_comments(str(sql or "").strip())
    if not text:
        return False, "SQL query fehlt"
    body = text.rstrip().rstrip(";").strip()
    if not body:
        return False, "SQL query fehlt"
    masked = _mask_strings(body)
    if ";" in masked:
        return False, "Nur eine einzelne SQL-Anweisung ist erlaubt"
    first = re.split(r"\s+", masked.lstrip(), maxsplit=1)[0].lower()
    if first not in _READ_PREFIXES:
        return False, "MotherDuck query erlaubt nur lesende SELECT-Anweisungen"
    match = _FORBIDDEN_SQL.search(masked)
    if match:
        return False, f"Schreibende SQL-Klausel nicht erlaubt: {match.group(1).lower()}"
    return True, "OK"


def apply_row_limit(sql: str, max_rows: int) -> str:
    """Append LIMIT when the query has no LIMIT clause."""
    body = str(sql or "").strip().rstrip(";").strip()
    if max_rows <= 0:
        return body
    if _LIMIT_CLAUSE.search(_mask_strings(body)):
        return body
    return f"{body} LIMIT {int(max_rows)}"


# ── Response parsing / limiting ───────────────────────────────────────────────
def parse_rpc_body(raw: str, content_type: str = "") -> tuple[dict[str, Any] | None, str]:
    """Parse a JSON or SSE (``data: {...}``) JSON-RPC response body."""
    text = (raw or "").strip()
    if not text:
        return None, "empty_response"
    looks_sse = "text/event-stream" in (content_type or "").lower() or text.startswith("data:")
    if looks_sse:
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[len("data:") :].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                parsed = json.loads(payload)
            except ValueError:
                continue
            if isinstance(parsed, dict) and ("result" in parsed or "error" in parsed):
                return parsed, ""
        return None, "invalid_sse_response"
    try:
        parsed = json.loads(text)
    except ValueError:
        return None, "invalid_json_response"
    if not isinstance(parsed, dict):
        return None, "invalid_jsonrpc_response"
    return parsed, ""


def _limit_value(value: Any, max_rows: int, max_chars: int) -> tuple[Any, bool]:
    """Trim long lists/texts in structured output."""
    if isinstance(value, list):
        truncated = len(value) > max_rows
        out = [_limit_value(item, max_rows, max_chars)[0] for item in value[:max_rows]]
        return out, truncated
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        truncated = False
        for key, item in value.items():
            limited, sub_trunc = _limit_value(item, max_rows, max_chars)
            result[key] = limited
            truncated = truncated or sub_trunc
        return result, truncated
    if isinstance(value, str):
        if len(value) > max_chars:
            return value[:max_chars], True
        return value, False
    return value, False


# ── Outbound client ───────────────────────────────────────────────────────────
class MotherDuckMCPClient:
    def __init__(
        self,
        config: MotherDuckConfig | None = None,
        *,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.cfg = config or load_config()
        self._opener = opener or urllib.request.urlopen
        self._rpc_id = 0
        self.protocol_version: str = PROTOCOL_VERSION
        self._server_info: dict[str, Any] = {}

    def _sanitize(self, text: str) -> str:
        return redact_secret(text, self.cfg.token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.cfg.token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "User-Agent": "Isaac-MotherDuck/1.0",
            "MCP-Protocol-Version": self.protocol_version,
        }

    def _post_rpc(self, method: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if not self.cfg.enabled:
            return {"ok": False, "error": "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)"}
        self._rpc_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._rpc_id,
            "method": method,
            "params": dict(params or {}),
        }
        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.cfg.url,
                data=data,
                headers=self._headers(),
                method="POST",
            )
            with self._opener(req, timeout=self.cfg.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                content_type = ""
                headers = getattr(resp, "headers", None)
                if headers is not None and hasattr(headers, "get"):
                    content_type = headers.get("Content-Type", "") or ""
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                body = ""
            detail = self._sanitize(body).replace("\n", " ").strip()
            return {
                "ok": False,
                "error": f"motherduck_http_{exc.code}" + (f": {detail}" if detail else ""),
            }
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            code = type(exc).__name__
            return {"ok": False, "error": f"motherduck_transport_error:{code}"}

        parsed, parse_error = parse_rpc_body(raw, content_type)
        if parse_error or parsed is None:
            return {"ok": False, "error": f"motherduck_response_error:{parse_error}"}
        if parsed.get("error"):
            err = parsed["error"]
            msg = err.get("message", "jsonrpc error") if isinstance(err, dict) else str(err)
            return {"ok": False, "error": self._sanitize(str(msg))[:500]}
        result = parsed.get("result")
        return {"ok": True, "result": result if isinstance(result, dict) else {}}

    def initialize(self) -> dict[str, Any]:
        res = self._post_rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": dict(CLIENT_INFO),
            },
        )
        if res.get("ok"):
            result = res.get("result") or {}
            negotiated = str(result.get("protocolVersion") or "").strip()
            if negotiated:
                self.protocol_version = negotiated
            info = result.get("serverInfo")
            self._server_info = dict(info) if isinstance(info, dict) else {}
            log.info("MotherDuck MCP initialize ok (protocol=%s)", self.protocol_version)
        else:
            log.warning("MotherDuck MCP initialize failed: %s", res.get("error", "")[:120])
        return res

    def list_tools(self) -> dict[str, Any]:
        res = self._post_rpc("tools/list", {})
        if not res.get("ok"):
            return res
        tools = (res.get("result") or {}).get("tools") or []
        return {"ok": True, "tools": tools if isinstance(tools, list) else []}

    def check_tool_policy(self, name: str) -> tuple[bool, str]:
        """Local allowlist / write-gating check before any network call."""
        tool = str(name or "").strip()
        if not tool:
            return False, "MotherDuck tool name fehlt"
        if self.cfg.allowed_tools is not None and tool not in self.cfg.allowed_tools:
            return False, f"MotherDuck tool nicht allowlisted: {tool}"
        if tool in READ_TOOLS:
            return True, "OK"
        if tool in WRITE_TOOLS:
            if not self.cfg.allow_write:
                return False, "MotherDuck write tools are disabled (set ISAAC_MCP_ALLOW_WRITE=1)"
            return True, "OK"
        return False, f"MotherDuck tool nicht freigegeben: {tool}"

    def call_tool(self, name: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        tool = str(name or "").strip()
        allowed, reason = self.check_tool_policy(tool)
        if not allowed:
            return _contract_error(reason, tool, prefix="policy")
        if not self.cfg.enabled:
            return _contract_error(
                "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)",
                tool,
                prefix="disabled",
            )
        args = dict(arguments or {})
        if tool == "query":
            sql = str(args.get("sql") or "")
            sql_ok, sql_reason = validate_readonly_sql(sql)
            if not sql_ok:
                return _contract_error(sql_reason, tool, prefix="readonly")
        res = self._post_rpc("tools/call", {"name": tool, "arguments": args})
        if not res.get("ok"):
            log.warning("MotherDuck MCP tool failed: tool=%s", tool)
            return _contract_error(res.get("error", "motherduck_mcp_failed"), tool)
        mcp_result = res.get("result") or {}
        content = mcp_result.get("content") or []
        text = ""
        if isinstance(content, list) and content and isinstance(content[0], dict):
            text = str(content[0].get("text") or "")
        is_error = bool(mcp_result.get("isError"))
        if is_error:
            err = self._sanitize(text or "motherduck_tool_error")[:500]
            log.warning("MotherDuck tool returned isError: tool=%s", tool)
            return _contract_error(err, tool, prefix="tool")
        structured = mcp_result.get("structuredContent")
        limited_structured, struct_trunc = _limit_value(
            structured, self.cfg.max_rows, self.cfg.max_chars
        )
        text_trunc = len(text) > self.cfg.max_chars
        limited_text = text[: self.cfg.max_chars]
        truncated = bool(struct_trunc or text_trunc)
        output = {
            "tool": tool,
            "structured": limited_structured,
            "text": limited_text,
            "truncated": truncated,
        }
        return ensure_result_contract(
            {
                "ok": True,
                "output": output,
                "error": "",
                "metadata": {
                    "source": "motherduck_mcp",
                    "tool": tool,
                    "truncated": truncated,
                },
            },
            source=f"motherduck:{tool}",
        )


def _contract_error(error: str, tool: str, *, prefix: str = "error") -> dict[str, Any]:
    return ensure_result_contract(
        error_result(
            error,
            metadata={
                "source": f"motherduck_mcp:{prefix}",
                "tool": tool or "",
            },
        ),
        source=f"motherduck_mcp:{prefix}",
    )


def _audit(tool: str, ok: bool, detail: str = "") -> None:
    try:
        suffix = f" {detail}" if detail else ""
        AuditLog.action(
            "MotherDuck",
            "tool_call",
            f"tool={tool[:80]} ok={bool(ok)}{suffix}"[:240],
            erfolg=bool(ok),
        )
    except Exception:
        pass


def _clamp_rows(requested: Any, cfg: MotherDuckConfig) -> int:
    try:
        value = int(requested) if requested not in (None, "") else cfg.max_rows
    except (TypeError, ValueError):
        value = cfg.max_rows
    if value <= 0:
        value = cfg.max_rows
    return max(1, min(value, cfg.max_rows))


# ── Registry handlers (sync, called through MCPRegistry) ──────────────────────
def motherduck_query(
    sql: str = "",
    database: str = "",
    max_rows: int = 0,
    **kwargs: Any,
) -> dict[str, Any]:
    cfg = load_config()
    if not cfg.enabled:
        return _contract_error(
            "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)", "query", prefix="disabled"
        )
    if not str(database or "").strip():
        return _contract_error("database fehlt", "query", prefix="argument")
    ok, reason = validate_readonly_sql(sql)
    if not ok:
        _audit("query", False, "reason=readonly")
        return _contract_error(reason, "query", prefix="readonly")
    limit = _clamp_rows(max_rows, cfg)
    limited_sql = apply_row_limit(sql, limit)
    result = MotherDuckMCPClient(cfg).call_tool(
        "query", {"database": str(database).strip(), "sql": limited_sql}
    )
    _audit("query", bool(result.get("ok")), f"database={str(database).strip()[:60]} rows={limit}")
    return result


def motherduck_list_databases(
    keywords: str = "",
    limit: int = 0,
    **kwargs: Any,
) -> dict[str, Any]:
    cfg = load_config()
    if not cfg.enabled:
        return _contract_error(
            "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)",
            "list_databases",
            prefix="disabled",
        )
    args: dict[str, Any] = {"limit": _clamp_rows(limit, cfg)}
    if str(keywords or "").strip():
        args["keywords"] = str(keywords).strip()
    result = MotherDuckMCPClient(cfg).call_tool("list_databases", args)
    _audit("list_databases", bool(result.get("ok")))
    return result


def motherduck_list_tables(
    database: str = "",
    schema: str = "",
    keywords: str = "",
    limit: int = 0,
    **kwargs: Any,
) -> dict[str, Any]:
    cfg = load_config()
    if not cfg.enabled:
        return _contract_error(
            "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)",
            "list_tables",
            prefix="disabled",
        )
    db = str(database or "").strip()
    if not db:
        return _contract_error("database fehlt", "list_tables", prefix="argument")
    args: dict[str, Any] = {"database": db, "limit": _clamp_rows(limit, cfg)}
    if str(schema or "").strip():
        args["schema"] = str(schema).strip()
    if str(keywords or "").strip():
        args["keywords"] = str(keywords).strip()
    result = MotherDuckMCPClient(cfg).call_tool("list_tables", args)
    _audit("list_tables", bool(result.get("ok")), f"database={db[:60]}")
    return result


def motherduck_execute(
    tool: str = "",
    arguments: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Call a MotherDuck write tool (requires ISAAC_MCP_ALLOW_WRITE=1)."""
    cfg = load_config()
    name = str(tool or "").strip()
    if not cfg.enabled:
        return _contract_error(
            "MotherDuck MCP deaktiviert (ISAAC_MOTHERDUCK_TOKEN fehlt)", name, prefix="disabled"
        )
    client = MotherDuckMCPClient(cfg)
    allowed, reason = client.check_tool_policy(name)
    if not allowed:
        _audit(name or "unknown", False, "reason=policy")
        return _contract_error(reason, name, prefix="policy")
    if name not in WRITE_TOOLS:
        _audit(name, False, "reason=not_write_tool")
        return _contract_error(
            f"{name} ist kein MotherDuck-Schreibtool; lesende Tools haben eigene Isaac-Tools",
            name,
            prefix="policy",
        )
    args = dict(arguments or {}) if isinstance(arguments, Mapping) else {}
    result = client.call_tool(name, args)
    _audit(name, bool(result.get("ok")))
    return result
