from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict

import aiohttp

MODERN_MCP_PROTOCOL_VERSION = os.getenv("ISAAC_MCP_PROTOCOL_VERSION", "2026-07-28")
LEGACY_MCP_PROTOCOL_VERSION = "2024-11-05"
MODERN_MCP_ERA = "modern"
LEGACY_MCP_ERA = "legacy"
MCP_CLIENT_INFO: Dict[str, str] = {"name": "isaac-mcp-client", "version": "1.1"}


def _modern_preferred_default() -> bool:
    raw = os.getenv("ISAAC_MCP_MODERN", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


class MCPClient:
    def __init__(
        self,
        base_url: str,
        *,
        prefer_jsonrpc: bool = True,
        prefer_modern: bool | None = None,
    ):
        base_url = (base_url or "").rstrip("/")
        self.base_url = base_url
        if self.base_url.endswith("/api/mcp"):
            self.api_base = self.base_url
        else:
            self.api_base = self.base_url + "/api/mcp"
        # Modern (2026-07-28) is stateless: every request carries its protocol
        # version and client identity in ``_meta`` plus transport headers, so it
        # posts to the bare MCP endpoint. The legacy era keeps the
        # ``initialize`` handshake on ``/jsonrpc``.
        self.mcp_url = self.api_base
        self.jsonrpc_url = f"{self.api_base}/jsonrpc"
        self.prefer_jsonrpc = prefer_jsonrpc
        self.prefer_modern = (
            _modern_preferred_default() if prefer_modern is None else bool(prefer_modern)
        )
        self._transport: str | None = None
        self._rpc_id = 0
        self._session: aiohttp.ClientSession | None = None
        self._initialized = False
        self._era: str | None = None
        self.protocol_version: str | None = None
        self._tools_cache: list[Dict[str, Any]] = []
        self._modern_probe: Dict[str, Any] | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=20)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def __aenter__(self):
        await self._get_session()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.close()

    async def close(self):
        """Close the shared ClientSession and drop the connector.

        Without this (and without callers using ``async with`` / ``finally``),
        aiohttp logs ``Unclosed client session`` / ``Unclosed connector`` —
        seen heavily on Dashboard ``/api/monitor/state`` polls (ISAAC-4/7).
        """
        sess = self._session
        self._session = None
        self._initialized = False
        self._era = None
        self.protocol_version = None
        self._tools_cache = []
        if sess is not None and not sess.closed:
            await sess.close()
            # Let the connector finish closing transports (aiohttp guidance).
            await asyncio.sleep(0)

    @property
    def transport(self) -> str:
        return self._transport or "rest"

    @property
    def era(self) -> str:
        """``modern`` (2026-07-28), ``legacy`` (initialize handshake) or ``rest``."""
        return self._era or "rest"

    async def _next_rpc_id(self) -> int:
        self._rpc_id += 1
        return self._rpc_id

    async def notify(self, method: str, params: Dict[str, Any] | None = None) -> None:
        payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        try:
            sess = await self._get_session()
            async with sess.post(self.jsonrpc_url, json=payload):
                return
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return

    def modern_headers(self, method: str, name: str = "") -> Dict[str, str]:
        """Transport headers required by the modern stateless HTTP binding."""
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": MODERN_MCP_PROTOCOL_VERSION,
            "Mcp-Method": method,
        }
        if name:
            headers["Mcp-Name"] = name
        return headers

    def modern_payload(
        self,
        method: str,
        params: Dict[str, Any] | None = None,
        req_id: int | None = None,
    ) -> Dict[str, Any]:
        """JSON-RPC body with per-request version/identity metadata (no session)."""
        body = dict(params or {})
        meta = dict(body.get("_meta") or {})
        meta.setdefault(
            "io.modelcontextprotocol/protocolVersion", MODERN_MCP_PROTOCOL_VERSION
        )
        meta.setdefault("io.modelcontextprotocol/clientInfo", dict(MCP_CLIENT_INFO))
        body["_meta"] = meta
        return {
            "jsonrpc": "2.0",
            "id": req_id if req_id is not None else 1,
            "method": method,
            "params": body,
        }

    async def _modern_post(
        self,
        method: str,
        params: Dict[str, Any] | None = None,
        req_id: int | None = None,
    ) -> Dict[str, Any]:
        payload = self.modern_payload(method, params, req_id)
        name = str((params or {}).get("name") or (params or {}).get("uri") or "").strip()
        headers = self.modern_headers(method, name)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                sess = await self._get_session()
                async with sess.post(self.mcp_url, json=payload, headers=headers) as res:
                    data = await self._parse_response(res)
                    if data.get("error"):
                        return {
                            "ok": False,
                            "status_code": res.status,
                            "error": data["error"].get("message", "jsonrpc error"),
                            "jsonrpc": data,
                        }
                    return {
                        "ok": True,
                        "status_code": res.status,
                        "result": data.get("result", {}),
                        "jsonrpc": data,
                    }
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.2)
                    continue
                break
        return {
            "ok": False,
            "status_code": 503,
            "error": (
                "mcp_modern_failed:"
                f"{last_error.__class__.__name__ if last_error else 'unknown'}"
            ),
        }

    async def rpc(
        self,
        method: str,
        params: Dict[str, Any] | None = None,
        req_id: int | None = None,
    ) -> Dict[str, Any]:
        req_id = req_id if req_id is not None else await self._next_rpc_id()
        if self._era == MODERN_MCP_ERA:
            return await self._modern_post(method, params, req_id)
        return await self._legacy_post(method, params, req_id)

    async def _legacy_post(
        self,
        method: str,
        params: Dict[str, Any] | None = None,
        req_id: int | None = None,
    ) -> Dict[str, Any]:
        req_id = req_id if req_id is not None else await self._next_rpc_id()
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        }
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                sess = await self._get_session()
                async with sess.post(self.jsonrpc_url, json=payload) as res:
                    data = await self._parse_response(res)
                    if data.get("error"):
                        return {
                            "ok": False,
                            "status_code": res.status,
                            "error": data["error"].get("message", "jsonrpc error"),
                            "jsonrpc": data,
                        }
                    return {
                        "ok": True,
                        "status_code": res.status,
                        "result": data.get("result", {}),
                        "jsonrpc": data,
                    }
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.2)
                    continue
                break
        return {
            "ok": False,
            "status_code": 503,
            "error": f"mcp_jsonrpc_failed:{last_error.__class__.__name__ if last_error else 'unknown'}",
        }

    async def ensure_jsonrpc(self) -> bool:
        """Pick a transport era once: modern stateless first, legacy handshake second."""
        if self._initialized and self._era is not None:
            return True
        if not self.prefer_jsonrpc:
            self._transport = "rest"
            return False
        if self.prefer_modern and await self._detect_modern():
            return True
        return await self._init_legacy()

    async def _detect_modern(self) -> bool:
        """Probe the modern binding; a rejection means the server is legacy-only."""
        probe = await self._modern_post("tools/list", {}, await self._next_rpc_id())
        if not probe.get("ok"):
            self._modern_probe = {
                "status_code": probe.get("status_code"),
                "error": probe.get("error", ""),
            }
            return False
        self._era = MODERN_MCP_ERA
        self._transport = "jsonrpc"
        self._initialized = True
        self.protocol_version = MODERN_MCP_PROTOCOL_VERSION
        tools = probe.get("result", {}).get("tools", [])
        self._tools_cache = tools if isinstance(tools, list) else []
        return True

    async def _init_legacy(self) -> bool:
        init = await self._legacy_post(
            "initialize",
            {
                "protocolVersion": LEGACY_MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": dict(MCP_CLIENT_INFO),
            },
        )
        if not init.get("ok"):
            self._transport = "rest"
            self._era = None
            return False
        self._era = LEGACY_MCP_ERA
        self._transport = "jsonrpc"
        self._initialized = True
        negotiated = str(init.get("result", {}).get("protocolVersion") or "").strip()
        self.protocol_version = negotiated or LEGACY_MCP_PROTOCOL_VERSION
        await self.notify("notifications/initialized")
        return True

    async def _get(self, path: str) -> Dict[str, Any]:
        return await self._request("get", path)

    async def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self._request("post", path, payload)

    async def _request(
        self,
        method: str,
        path: str,
        payload: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                sess = await self._get_session()
                url = f"{self.api_base}{path}"
                if method == "get":
                    async with sess.get(url) as res:
                        return await self._parse_response(res)
                async with sess.post(url, json=payload or {}) as res:
                    return await self._parse_response(res)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = exc
                if attempt == 0:
                    await asyncio.sleep(0.2)
                    continue
                break
        return {
            "ok": False,
            "status_code": 503,
            "error": f"mcp_request_failed:{last_error.__class__.__name__ if last_error else 'unknown'}",
        }

    async def _parse_response(self, res: aiohttp.ClientResponse) -> Dict[str, Any]:
        try:
            data = await res.json(content_type=None)
            if isinstance(data, dict):
                data.setdefault("status_code", res.status)
                return data
            return {"ok": res.status < 400, "status_code": res.status, "data": data}
        except (aiohttp.ContentTypeError, ValueError):
            text = await res.text()
            return {"ok": res.status < 400, "status_code": res.status, "content": text[:2000]}

    async def capabilities(self) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            tools = (await self.rpc("tools/list")).get("result", {})
            resources = (await self.rpc("resources/list")).get("result", {})
            prompts = (await self.rpc("prompts/list")).get("result", {})
            return {
                "ok": True,
                "transport": "jsonrpc",
                "capabilities": {
                    "server": {"name": "isaac", "version": "5.3"},
                    "protocolVersion": self.protocol_version or LEGACY_MCP_PROTOCOL_VERSION,
                    "era": self.era,
                    "tools": [t.get("name") for t in tools.get("tools", [])],
                    "resources": [r.get("uri") for r in resources.get("resources", [])],
                    "prompts": [p.get("name") for p in prompts.get("prompts", [])],
                },
            }
        data = await self._get("/capabilities")
        if isinstance(data, dict):
            data["transport"] = "rest"
        return data

    async def resources(self) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("resources/list")
            return {"ok": result.get("ok"), "resources": result.get("result", {}).get("resources", [])}
        return await self._get("/resources")

    async def read_resource(
        self,
        uri: str,
        params: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("resources/read", {"uri": uri, "params": params or {}})
            if not result.get("ok"):
                return result
            contents = result.get("result", {}).get("contents", [])
            resource = None
            if contents:
                text = contents[0].get("text", "")
                try:
                    resource = json.loads(text)
                except (json.JSONDecodeError, TypeError):
                    resource = text
            return {"ok": True, "uri": uri, "resource": resource, "transport": "jsonrpc"}
        return await self._post("/resource/read", {"uri": uri, "params": params or {}})

    async def prompts(self) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("prompts/list")
            return {"ok": result.get("ok"), "prompts": result.get("result", {}).get("prompts", [])}
        return await self._get("/prompts")

    async def get_prompt(
        self,
        name: str,
        arguments: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("prompts/get", {"name": name, "arguments": arguments or {}})
            if not result.get("ok"):
                return result
            messages = result.get("result", {}).get("messages", [])
            prompt = ""
            if messages:
                content = messages[0].get("content", {})
                prompt = content.get("text", "") if isinstance(content, dict) else str(content)
            return {"ok": True, "name": name, "prompt": prompt, "transport": "jsonrpc"}
        return await self._post("/prompts/get", {"name": name, "arguments": arguments or {}})

    async def tools(self) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("tools/list")
            return {"ok": result.get("ok"), "tools": result.get("result", {}).get("tools", [])}
        return await self._get("/tools")

    async def invoke_tool(
        self,
        name: str,
        arguments: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        if await self.ensure_jsonrpc():
            result = await self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
            if not result.get("ok"):
                return result
            mcp_result = result.get("result", {})
            content = mcp_result.get("content", [])
            text = ""
            if content:
                text = content[0].get("text", "")
            try:
                output = json.loads(text) if text else {}
            except (json.JSONDecodeError, TypeError):
                output = text
            return {
                "ok": not mcp_result.get("isError"),
                "output": output,
                "content": content,
                "transport": "jsonrpc",
                "metadata": {"tool": name},
            }
        return await self._post("/tools/invoke", {"name": name, "arguments": arguments or {}})