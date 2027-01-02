"""Regression tests for the MotherDuck MCP outbound adapter (mocked HTTP, no network)."""

from __future__ import annotations

import tests_isolation  # noqa: F401 — isolate audit/data writes

import http.client
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import patch

from config import Level
from mcp_registry import MCP_TOOL_PRIVILEGES, MCPRegistry, get_mcp_registry
from isaac_mcp import IsaacMCPService, TOOL_POLICIES
import motherduck_mcp
from motherduck_mcp import (
    MotherDuckConfig,
    MotherDuckMCPClient,
    apply_row_limit,
    load_config,
    parse_rpc_body,
    redact_secret,
    validate_readonly_sql,
)

TOKEN = "md_test_secret_token_9f3a7c"
ENV_KEYS = (
    "ISAAC_MOTHERDUCK_TOKEN",
    "ISAAC_MOTHERDUCK_MCP_URL",
    "ISAAC_MOTHERDUCK_ALLOWED_TOOLS",
    "ISAAC_MCP_ALLOW_WRITE",
    "ISAAC_MOTHERDUCK_MAX_ROWS",
    "ISAAC_MOTHERDUCK_MAX_CHARS",
    "ISAAC_MOTHERDUCK_MAX_RESPONSE_BYTES",
    "ISAAC_MOTHERDUCK_TIMEOUT_S",
)


class _FakeResponse:
    def __init__(self, body: str, content_type: str = "application/json"):
        self._body = body.encode("utf-8")
        self.headers = {"Content-Type": content_type}

    def read(self, size=-1):
        if size is None or size < 0:
            return self._body
        return self._body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeOpener:
    """Records outgoing requests and returns queued responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, req, timeout=10):
        self.requests.append(
            {
                "url": req.full_url,
                "headers": dict(req.headers),
                "body": json.loads(req.data.decode("utf-8")),
                "timeout": timeout,
            }
        )
        item = self.responses.pop(0) if self.responses else (
            json.dumps({"jsonrpc": "2.0", "id": len(self.requests), "result": {"content": []}}),
            "application/json",
        )
        if isinstance(item, Exception):
            raise item
        if isinstance(item, tuple):
            return _FakeResponse(item[0], item[1])
        if isinstance(item, str):
            return _FakeResponse(item)
        return _FakeResponse(json.dumps(item))


def _jsonrpc(result=None, rid=1):
    return json.dumps({"jsonrpc": "2.0", "id": rid, "result": result or {}})


def _sse(result=None, rid=1):
    payload = json.dumps({"jsonrpc": "2.0", "id": rid, "result": result or {}})
    return f"event: message\ndata: {payload}\n\n"


class TestConfigAndRedaction(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for key in ENV_KEYS:
            os.environ.pop(key, None)

    def tearDown(self):
        self.env.stop()

    def test_missing_token_disables_integration(self):
        cfg = load_config()
        self.assertFalse(cfg.enabled)
        self.assertEqual(cfg.url, "https://api.motherduck.com/mcp")
        self.assertFalse(motherduck_mcp.enabled())

    def test_env_configuration(self):
        os.environ["ISAAC_MOTHERDUCK_TOKEN"] = TOKEN
        os.environ["ISAAC_MOTHERDUCK_MCP_URL"] = "https://example.test/mcp"
        os.environ["ISAAC_MOTHERDUCK_ALLOWED_TOOLS"] = "query,list_databases"
        os.environ["ISAAC_MCP_ALLOW_WRITE"] = "1"
        cfg = load_config()
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.url, "https://example.test/mcp")
        self.assertEqual(cfg.allowed_tools, frozenset({"query", "list_databases"}))
        self.assertTrue(cfg.allow_write)

    def test_redaction_removes_token(self):
        msg = f"HTTP 401 for Bearer {TOKEN} / token={TOKEN}"
        red = redact_secret(msg, TOKEN)
        self.assertNotIn(TOKEN, red)
        self.assertIn("[REDACTED]", red)


class TestResponseParsingAndGuard(unittest.TestCase):
    def test_parse_json_and_sse(self):
        parsed, err = parse_rpc_body(_jsonrpc({"tools": [{"name": "query"}]}), "application/json")
        self.assertEqual(err, "")
        self.assertEqual(parsed["result"]["tools"][0]["name"], "query")

        parsed, err = parse_rpc_body(_sse({"structuredContent": {"ok": True}}), "text/event-stream")
        self.assertEqual(err, "")
        self.assertTrue(parsed["result"]["structuredContent"]["ok"])

        parsed, err = parse_rpc_body("not json", "application/json")
        self.assertIsNone(parsed)
        self.assertTrue(err)

    def test_readonly_sql_guard(self):
        for sql in (
            "SELECT 1",
            "SELECT 1;",
            "select * from sample_data.nyc.taxi limit 5",
            "WITH t AS (SELECT 1 AS a) SELECT * FROM t",
            "SELECT 'delete from x' AS label",
            "SELECT replace('abc', 'a', 'z')",
            "SELECT \"update\" FROM t",
            "SELECT 1 AS \"a'b\"",
        ):
            ok, reason = validate_readonly_sql(sql)
            self.assertTrue(ok, f"{sql}: {reason}")
        for sql in (
            "",
            "INSERT INTO x VALUES (1)",
            "UPDATE x SET a = 1",
            "DROP TABLE x",
            "DELETE FROM x",
            "SELECT 1; DROP TABLE x",
            "WITH d AS (DELETE FROM x RETURNING *) SELECT * FROM d",
            "ATTACH 'x.db'",
            "SELECT 1 AS \"a'b\"; DROP TABLE t; SELECT 2 AS \"c'd\"",
            "SELECT 1 /* ' */; DROP TABLE t",
            "SELECT 1 -- '\n; DROP TABLE t",
            "SELECT $$a;b$$; DROP TABLE t",
        ):
            ok, _ = validate_readonly_sql(sql)
            self.assertFalse(ok, sql)

    def test_row_limit_applied_when_missing(self):
        self.assertEqual(apply_row_limit("SELECT 1", 25), "SELECT 1 LIMIT 25")
        self.assertEqual(apply_row_limit("SELECT * FROM t LIMIT 3", 25), "SELECT * FROM t LIMIT 3")
        self.assertEqual(apply_row_limit("SELECT 'limit' AS x", 25), "SELECT 'limit' AS x LIMIT 25")

    def test_row_limit_enforces_outer_cap(self):
        self.assertEqual(apply_row_limit("SELECT * FROM t LIMIT 100", 5), "SELECT * FROM t LIMIT 5")
        self.assertEqual(
            apply_row_limit("SELECT * FROM (SELECT * FROM t LIMIT 100)", 5),
            "SELECT * FROM (SELECT * FROM t LIMIT 100) LIMIT 5",
        )
        self.assertEqual(
            apply_row_limit("SELECT 1 -- trailing comment", 25),
            "SELECT 1 -- trailing comment\nLIMIT 25",
        )

    def test_row_limit_skips_describe_and_show_table_forms(self):
        for sql in (
            "DESCRIBE tbl",
            "DESC tbl",
            "SHOW ALL TABLES",
            "SUMMARIZE tbl",
        ):
            self.assertEqual(apply_row_limit(sql, 25), sql)
        self.assertEqual(apply_row_limit("DESCRIBE SELECT 1", 25), "DESCRIBE SELECT 1 LIMIT 25")

    def test_limit_value_keeps_nested_lists_and_flags(self):
        limited, truncated = motherduck_mcp._limit_value(["abcdefgh"], 2, 3)
        self.assertEqual(limited, ["abc"])
        self.assertTrue(truncated)

        limited, truncated = motherduck_mcp._limit_value(
            {"rows": [["a", "b", "c"], ["d"]]}, 2, 10
        )
        self.assertEqual(limited["rows"], [["a", "b", "c"], ["d"]])
        self.assertFalse(truncated)

        limited, truncated = motherduck_mcp._limit_value(
            {"rows": list(range(5))}, 2, 10
        )
        self.assertEqual(limited["rows"], [0, 1])
        self.assertTrue(truncated)

    def test_redirect_handler_blocks_following(self):
        self.assertIsNone(
            motherduck_mcp._NoRedirectHandler().redirect_request(
                None, None, 302, "Found", {}, "https://evil.example/"
            )
        )


class TestMotherDuckClient(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["ISAAC_MOTHERDUCK_TOKEN"] = TOKEN

    def tearDown(self):
        self.env.stop()

    def test_initialize_sends_headers_and_protocol(self):
        opener = _FakeOpener([_jsonrpc({"protocolVersion": "2025-06-18", "serverInfo": {"name": "motherduck"}})])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.initialize()
        self.assertTrue(res["ok"])
        req = opener.requests[0]
        self.assertEqual(req["url"], "https://api.motherduck.com/mcp")
        self.assertEqual(req["body"]["method"], "initialize")
        self.assertEqual(req["body"]["params"]["protocolVersion"], "2025-06-18")
        self.assertEqual(req["headers"]["Authorization"], f"Bearer {TOKEN}")
        self.assertIn("application/json", req["headers"]["Accept"])
        self.assertIn("text/event-stream", req["headers"]["Accept"])

    def test_tools_list_json(self):
        tools = [{"name": "query"}, {"name": "list_databases"}]
        opener = _FakeOpener([_jsonrpc({"tools": tools})])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.list_tools()
        self.assertTrue(res["ok"])
        self.assertEqual([t["name"] for t in res["tools"]], ["query", "list_databases"])
        self.assertEqual(opener.requests[0]["body"]["method"], "tools/list")

    def test_tools_call_json_response(self):
        payload = {
            "structuredContent": {"databases": [{"name": "sample_data"}], "count": 1, "success": True},
            "content": [{"type": "text", "text": json.dumps({"databases": [{"name": "sample_data"}]})}],
        }
        opener = _FakeOpener([_jsonrpc(payload)])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("list_databases", {"limit": 10})
        self.assertTrue(res["ok"])
        self.assertEqual(res["output"]["tool"], "list_databases")
        self.assertEqual(res["output"]["structured"]["count"], 1)
        self.assertIn("sample_data", res["output"]["text"])
        self.assertEqual(opener.requests[0]["body"]["method"], "tools/call")
        self.assertEqual(opener.requests[0]["body"]["params"]["name"], "list_databases")

    def test_tools_call_sse_response(self):
        payload = {
            "structuredContent": {"ok": True},
            "content": [{"type": "text", "text": "SELECT 1\n1\n1 row"}],
        }
        opener = _FakeOpener([(_sse(payload), "text/event-stream")])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("query", {"database": "my_db", "sql": "SELECT 1"})
        self.assertTrue(res["ok"])
        self.assertIn("SELECT 1", res["output"]["text"])

    def test_write_tool_rejected_without_allow_write(self):
        opener = _FakeOpener([])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("query_rw", {"sql": "UPDATE t SET a=1"})
        self.assertFalse(res["ok"])
        self.assertIn("ISAAC_MCP_ALLOW_WRITE", res["error"])
        self.assertEqual(opener.requests, [])

        res = client.call_tool("save_dive", {})
        self.assertFalse(res["ok"])
        self.assertEqual(opener.requests, [])

    def test_write_tool_allowed_with_flag(self):
        os.environ["ISAAC_MCP_ALLOW_WRITE"] = "1"
        opener = _FakeOpener([_jsonrpc({"structuredContent": {"success": True}, "content": []})])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("save_dive", {"name": "test"})
        self.assertTrue(res["ok"])
        self.assertEqual(len(opener.requests), 1)

    def test_missing_token_returns_disabled_without_network(self):
        os.environ.pop("ISAAC_MOTHERDUCK_TOKEN", None)
        opener = _FakeOpener([])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertIn("deaktiviert", res["error"])
        self.assertEqual(opener.requests, [])
        handler_res = motherduck_mcp.motherduck_list_databases()
        self.assertFalse(handler_res["ok"])
        self.assertIn("deaktiviert", handler_res["error"])

    def test_allowed_tools_narrows_read_allowlist(self):
        os.environ["ISAAC_MOTHERDUCK_ALLOWED_TOOLS"] = "query"
        opener = _FakeOpener([])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertIn("allowlisted", res["error"])
        self.assertEqual(opener.requests, [])

    def test_token_is_redacted_in_errors_and_logs(self):
        import urllib.error

        def failing_http_error(req, timeout=10):
            raise urllib.error.HTTPError(
                req.full_url,
                401,
                "Unauthorized",
                hdrs=None,
                fp=None,
            )

        client = MotherDuckMCPClient(load_config(), opener=failing_http_error)
        with self.assertLogs("Isaac.MotherDuck.MCP", level="DEBUG") as logs:
            res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertNotIn(TOKEN, json.dumps(res))
        self.assertNotIn(TOKEN, "\n".join(logs.output))

    def test_preserves_all_text_blocks_and_truncation(self):
        payload = {
            "content": [
                {"type": "text", "text": "first"},
                {"type": "text", "text": "second"},
            ]
        }
        opener = _FakeOpener([_jsonrpc(payload)])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.call_tool("list_databases", {})
        self.assertTrue(res["ok"])
        self.assertEqual(res["output"]["text"], "first\nsecond")
        self.assertFalse(res["output"]["truncated"])

        cfg = MotherDuckConfig(token=TOKEN, max_chars=10)
        long_payload = {"content": [{"type": "text", "text": "x" * 20}]}
        opener = _FakeOpener([_jsonrpc(long_payload)])
        client = MotherDuckMCPClient(cfg, opener=opener)
        res = client.call_tool("list_databases", {})
        self.assertTrue(res["output"]["truncated"])
        self.assertEqual(res["output"]["text"], "x" * 10)

    def test_rejects_malformed_rpc_and_tool_replies(self):
        cases = [
            (json.dumps({}), "invalid_jsonrpc_version"),
            (json.dumps({"jsonrpc": "2.0", "id": 1, "result": None}), "invalid_result"),
            (_jsonrpc({"content": []}, rid=99), "id_mismatch"),
            (_jsonrpc({}), "invalid_tool_result"),
        ]
        for raw_reply, reason in cases:
            opener = _FakeOpener([raw_reply])
            client = MotherDuckMCPClient(load_config(), opener=opener)
            res = client.call_tool("list_databases", {})
            self.assertFalse(res["ok"], reason)
            self.assertIn("motherduck_response_error:", res["error"])
            self.assertIn(reason, res["error"])

        opener = _FakeOpener([_jsonrpc({"tools": "not-a-list"})])
        client = MotherDuckMCPClient(load_config(), opener=opener)
        res = client.list_tools()
        self.assertFalse(res["ok"])
        self.assertIn("invalid_tools_result", res["error"])

    def test_response_size_is_bounded_before_decoding(self):
        cfg = MotherDuckConfig(token=TOKEN, max_response_bytes=1024)
        opener = _FakeOpener([("x" * 5000, "application/json")])
        client = MotherDuckMCPClient(cfg, opener=opener)
        res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertIn("motherduck_response_error:response_too_large", res["error"])

    def test_http_error_redacts_token_before_truncating(self):
        body = "x" * 290 + TOKEN + "tail"

        def failing(req, timeout=10):
            raise urllib.error.HTTPError(
                req.full_url,
                401,
                "Unauthorized",
                hdrs=None,
                fp=io.BytesIO(body.encode("utf-8")),
            )

        client = MotherDuckMCPClient(load_config(), opener=failing)
        res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertIn("[REDACTED]", res["error"])
        self.assertNotIn(TOKEN[:10], res["error"])

    def test_incomplete_read_returns_transport_contract_error(self):
        def failing(req, timeout=10):
            raise http.client.IncompleteRead(b"partial")

        client = MotherDuckMCPClient(load_config(), opener=failing)
        res = client.call_tool("list_databases", {})
        self.assertFalse(res["ok"])
        self.assertEqual(set(res), {"ok", "output", "error", "metadata"})
        self.assertIn("IncompleteRead", res["error"])

    def test_handler_enforces_requested_limit_and_skips_describe_limit(self):
        os.environ["ISAAC_MOTHERDUCK_MAX_ROWS"] = "100"
        payload = {
            "structuredContent": {"rows": list(range(100))},
            "content": [{"type": "text", "text": "ok"}],
        }
        opener = _FakeOpener(
            [
                _jsonrpc(payload),
                _jsonrpc(payload, rid=2),
                _jsonrpc(payload, rid=3),
            ]
        )
        client = MotherDuckMCPClient(load_config(), opener=opener)
        with patch("motherduck_mcp.MotherDuckMCPClient", return_value=client):
            res = motherduck_mcp.motherduck_query(
                sql="SELECT * FROM t", database="my_db", max_rows=5
            )
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["output"]["structured"]["rows"]), 5)
            self.assertTrue(res["output"]["truncated"])
            self.assertEqual(
                opener.requests[0]["body"]["params"]["arguments"]["sql"],
                "SELECT * FROM t LIMIT 5",
            )

            describe = motherduck_mcp.motherduck_query(
                sql="DESCRIBE tbl", database="my_db", max_rows=25
            )
            self.assertTrue(describe["ok"])
            self.assertEqual(
                opener.requests[1]["body"]["params"]["arguments"]["sql"],
                "DESCRIBE tbl",
            )
            describe_select = motherduck_mcp.motherduck_query(
                sql="DESCRIBE SELECT 1", database="my_db", max_rows=25
            )
            self.assertTrue(describe_select["ok"])
            self.assertEqual(
                opener.requests[2]["body"]["params"]["arguments"]["sql"],
                "DESCRIBE SELECT 1 LIMIT 25",
            )

    def test_early_rejections_are_audited(self):
        with patch("motherduck_mcp._audit") as audit:
            os.environ.pop("ISAAC_MOTHERDUCK_TOKEN", None)
            motherduck_mcp.motherduck_query(sql="SELECT 1", database="my_db")
            motherduck_mcp.motherduck_list_databases()
            motherduck_mcp.motherduck_list_tables(database="my_db")
            motherduck_mcp.motherduck_execute(tool="save_dive")
            os.environ["ISAAC_MOTHERDUCK_TOKEN"] = TOKEN
            motherduck_mcp.motherduck_query(sql="SELECT 1")
            motherduck_mcp.motherduck_list_tables()
        self.assertEqual(
            [call.args[0] for call in audit.call_args_list],
            ["query", "list_databases", "list_tables", "save_dive", "query", "list_tables"],
        )
        self.assertTrue(all(call.args[1] is False for call in audit.call_args_list))

    def test_query_handler_validates_database_and_limits(self):
        opener = _FakeOpener(
            [
                _jsonrpc(
                    {
                        "structuredContent": {"rows": list(range(500)), "success": True},
                        "content": [{"type": "text", "text": "x" * 20000}],
                    }
                )
            ]
        )
        os.environ["ISAAC_MOTHERDUCK_MAX_ROWS"] = "5"
        os.environ["ISAAC_MOTHERDUCK_MAX_CHARS"] = "1000"
        cfg = load_config()
        client = MotherDuckMCPClient(cfg, opener=opener)
        res = client.call_tool("query", {"database": "my_db", "sql": "SELECT * FROM t"})
        self.assertTrue(res["ok"])
        self.assertTrue(res["output"]["truncated"])
        self.assertEqual(len(res["output"]["structured"]["rows"]), 5)
        self.assertLessEqual(len(res["output"]["text"]), 1000)

        with patch("motherduck_mcp.MotherDuckMCPClient", return_value=client):
            missing_db = motherduck_mcp.motherduck_query(sql="SELECT 1")
            self.assertFalse(missing_db["ok"])
            self.assertIn("database", missing_db["error"])
            bad_sql = motherduck_mcp.motherduck_query(sql="DROP TABLE x", database="my_db")
            self.assertFalse(bad_sql["ok"])
            self.assertIn("SELECT", bad_sql["error"])
            ok = motherduck_mcp.motherduck_query(sql="SELECT * FROM t", database="my_db")
            self.assertTrue(ok["ok"])
        self.assertEqual(opener.requests[-1]["body"]["params"]["arguments"]["sql"], "SELECT * FROM t LIMIT 5")

    def test_transport_error_returns_contract(self):
        class _Boom(Exception):
            pass

        def failing(req, timeout=10):
            raise TimeoutError("timed out")

        client = MotherDuckMCPClient(load_config(), opener=failing)
        res = client.call_tool("get_connection_info", {})
        self.assertFalse(res["ok"])
        self.assertEqual(set(res), {"ok", "output", "error", "metadata"})
        self.assertIn("TimeoutError", res["error"])


class TestMotherDuckRegistryAndPolicy(unittest.TestCase):
    def test_registry_privileges_and_exposure_policies(self):
        names = {"isaac.motherduck_query", "isaac.motherduck_list_databases",
                 "isaac.motherduck_list_tables", "isaac.motherduck_execute"}
        self.assertTrue(names.issubset(set(MCP_TOOL_PRIVILEGES)))
        self.assertEqual(MCP_TOOL_PRIVILEGES["isaac.motherduck_query"], "read_memory")
        self.assertEqual(MCP_TOOL_PRIVILEGES["isaac.motherduck_list_tables"], "read_memory")
        self.assertEqual(MCP_TOOL_PRIVILEGES["isaac.motherduck_execute"], "write_memory")
        for name in names:
            self.assertIn(name, TOOL_POLICIES)
        self.assertEqual(TOOL_POLICIES["isaac.motherduck_query"].scope, "read")
        self.assertEqual(TOOL_POLICIES["isaac.motherduck_list_databases"].scope, "read")
        self.assertEqual(TOOL_POLICIES["isaac.motherduck_list_tables"].scope, "read")
        self.assertEqual(TOOL_POLICIES["isaac.motherduck_execute"].scope, "write")

        registered = {t["name"] for t in get_mcp_registry().tools()}
        self.assertTrue(names.issubset(registered))

    def test_external_mcp_write_requires_allow_write_and_stays_task(self):
        reg = MCPRegistry()
        reg.register_tool(
            "isaac.motherduck_execute",
            {"description": "write", "inputSchema": {"type": "object"}},
            handler=lambda **kwargs: {"ok": True},
        )
        service = IsaacMCPService(reg)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ISAAC_MCP_ALLOW_WRITE", None)
            denied = service.invoke(
                "isaac.motherduck_execute",
                {"tool": "save_dive", "arguments": {}},
                caller="MCP-HTTP",
                caller_level=Level.TASK,
            )
            self.assertFalse(denied["ok"])
            self.assertIn("write tools are disabled", denied["error"])

        with patch.dict(os.environ, {"ISAAC_MCP_ALLOW_WRITE": "1"}, clear=False):
            allowed = service.invoke(
                "isaac.motherduck_execute",
                {"tool": "save_dive", "arguments": {}},
                caller="MCP-HTTP",
                caller_level=Level.TASK,
            )
            self.assertTrue(allowed["ok"])

    def test_external_owner_override_rejected_for_read_tool(self):
        reg = MCPRegistry()
        reg.register_tool(
            "isaac.motherduck_list_databases",
            {"description": "read", "inputSchema": {"type": "object"}},
            handler=lambda **kwargs: {"ok": True},
        )
        service = IsaacMCPService(reg)
        res = service.invoke(
            "isaac.motherduck_list_databases",
            {"owner_override": True, "override_reason": "spoof"},
            caller="MCP-HTTP",
            caller_level=Level.TASK,
        )
        self.assertFalse(res["ok"])
        self.assertIn("Owner override", res["error"])


if __name__ == "__main__":
    unittest.main()
