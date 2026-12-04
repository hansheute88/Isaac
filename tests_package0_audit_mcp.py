from __future__ import annotations

import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import audit
import constitution as constitution_module
from audit import AuditLog
from constitution import Constitution
from config import Level
from isaac_mcp import PAUSED_REASON, IsaacMCPService
from privilege import PrivCtx, get_gate, steffen_ctx


class AuditSealTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = self._tmp.name
        self._old_audit_path = audit.AUDIT_PATH
        self._old_seal_path = audit.AUDIT_SEAL_PATH
        audit.AUDIT_PATH = Path(root) / "audit.jsonl"
        audit.AUDIT_SEAL_PATH = Path(root) / "audit.jsonl.seal.json"
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False
        os.environ.pop("ISAAC_AUDIT_RAW", None)

    def tearDown(self):
        audit.AUDIT_PATH = self._old_audit_path
        audit.AUDIT_SEAL_PATH = self._old_seal_path
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False
        os.environ.pop("ISAAC_AUDIT_RAW", None)

    def _entries(self) -> list[dict]:
        return [
            json.loads(line)
            for line in audit.AUDIT_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def test_hash_chain_and_seal_detect_tamper_and_truncation(self):
        for index in range(3):
            AuditLog.action("test", f"action-{index}", f"detail-{index}")

        verified = audit.verify_audit_file()
        self.assertTrue(verified["valid"], verified)
        self.assertEqual(verified["status"], "verified")
        self.assertEqual(verified["sealed_entries"], 3)
        self.assertEqual(verified["head_hash"], self._entries()[-1]["entry_hash"])

        original = audit.AUDIT_PATH.read_text(encoding="utf-8")
        lines = original.splitlines()
        tampered = json.loads(lines[1])
        tampered["detail"] = "changed"
        lines[1] = json.dumps(tampered)
        audit.AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        detected = audit.verify_audit_file()
        self.assertFalse(detected["valid"])
        self.assertEqual(detected["reason"], "entry_hash_mismatch")

        audit.AUDIT_PATH.write_text(
            "\n".join(original.splitlines()[:-1]) + "\n", encoding="utf-8"
        )
        truncated = audit.verify_audit_file()
        self.assertFalse(truncated["valid"])
        self.assertIn(
            truncated["reason"],
            {"sealed_count_mismatch", "entry_count_mismatch", "seal_head_mismatch"},
        )

    def test_legacy_prefix_is_preserved_and_sealed_on_first_write(self):
        legacy_line = json.dumps({"event_id": "legacy-1", "typ": "action", "detail": "old"}) + "\n"
        audit.AUDIT_PATH.write_text(legacy_line, encoding="utf-8")
        prefix_before = audit.AUDIT_PATH.read_bytes()

        first = AuditLog.action("test", "new", "new detail")
        entries = self._entries()
        self.assertTrue(audit.AUDIT_PATH.read_bytes().startswith(prefix_before))
        self.assertEqual(first["prev_hash"], hashlib.sha256(prefix_before).hexdigest())

        verified = audit.verify_audit_file()
        self.assertTrue(verified["valid"], verified)
        self.assertEqual(verified["legacy_entries"], 1)
        self.assertEqual(verified["sealed_entries"], 1)
        self.assertEqual(entries[0]["typ"], "action")

    def test_lineage_fields_are_persisted_and_resolvable(self):
        first = AuditLog.action(
            "test", "first", "one", run_id="run-1", producer="executor"
        )
        second = AuditLog.action(
            "test",
            "second",
            "two",
            run_id="run-1",
            caused_by_event_id=first["event_id"],
            producer="executor",
        )
        entries = self._entries()
        self.assertEqual(entries[-2]["run_id"], "run-1")
        self.assertEqual(entries[-1]["run_id"], "run-1")
        self.assertEqual(entries[-1]["caused_by_event_id"], first["event_id"])
        self.assertEqual(entries[-1]["producer"], "executor")
        self.assertEqual(second["prev_hash"], first["entry_hash"])

    def test_executor_task_creation_emits_run_lineage(self):
        from executor import Executor, TaskType

        executor = Executor.__new__(Executor)
        executor._tasks = {}
        task = executor.create_task(typ=TaskType.CHAT, prompt="lineage test")
        entry = self._entries()[-1]
        self.assertEqual(entry["typ"], "task")
        self.assertEqual(entry["run_id"], task.id)
        self.assertEqual(entry["producer"], "executor")

    def test_redaction_removes_pii_and_secrets_but_keeps_ids(self):
        private_key = (
            "-----BEGIN PRIVATE KEY-----\n"
            "c2VjcmV0\n"
            "-----END PRIVATE KEY-----"
        )
        AuditLog.steffen_input(
            "mail a@example.com phone +49 170 1234567 "
            "Bearer abcdefghijklmnop sk-1234567890abcdef " + private_key
        )
        entry = self._entries()[-1]
        raw = audit.AUDIT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("a@example.com", raw)
        self.assertNotIn("+49 170 1234567", raw)
        self.assertNotIn("sk-1234567890abcdef", raw)
        self.assertNotIn("c2VjcmV0", raw)
        self.assertIn("[REDACTED_EMAIL]", raw)
        self.assertIn("[REDACTED_PHONE]", raw)
        self.assertIn("[REDACTED_PRIVATE_KEY]", raw)
        self.assertEqual(self._entries()[-1]["event_id"], entry["event_id"])

        AuditLog.action(
            "test",
            "secrets",
            "data",
            data={
                "access_token": "sk-live-secret",
                "total_tokens": 12,
                "hash": "abc123",
            },
        )
        last = self._entries()[-1]
        self.assertEqual(last["access_token"], "[REDACTED]")
        self.assertEqual(last["total_tokens"], 12)
        self.assertEqual(last["hash"], "abc123")

    def test_truncated_private_key_block_is_redacted_at_field_boundary(self):
        prefix = "x" * 460
        private_key = (
            "-----BEGIN PRIVATE KEY-----\n"
            + "c2VjcmV0" * 20
            + "\n-----END PRIVATE KEY-----"
        )
        AuditLog.steffen_input(prefix + private_key)
        raw = audit.AUDIT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("-----BEGIN", raw)
        self.assertNotIn("c2VjcmV0", raw)
        self.assertIn("[REDACTED_PRIVATE_KEY]", raw)

    def test_raw_owner_mode_is_audited_and_keeps_payload(self):
        os.environ["ISAAC_AUDIT_RAW"] = "1"
        AuditLog.steffen_input("raw a@example.com")
        entries = self._entries()
        self.assertTrue(any(item.get("aktion") == "raw_mode_enabled" for item in entries))
        self.assertIn("a@example.com", audit.AUDIT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(entries[-1]["redaction"], "raw_owner_mode")
        self.assertTrue(audit.verify_audit_file()["valid"])

    def test_legacy_log_without_seal_is_readable_but_unverified(self):
        audit.AUDIT_PATH.write_text(
            json.dumps({"event_id": "legacy-1", "typ": "action", "detail": "old"}) + "\n",
            encoding="utf-8",
        )
        verified = audit.verify_audit_file()
        self.assertTrue(verified["valid"])
        self.assertEqual(verified["status"], "legacy-unverified")

    def test_module_cli_audit_verify_reports_integrity_and_fails_closed(self):
        AuditLog.action("cli", "write", "ok")
        command = [
            sys.executable,
            "-m",
            "audit",
            "--verify",
            "--path",
            str(audit.AUDIT_PATH),
            "--seal",
            str(audit.AUDIT_SEAL_PATH),
        ]
        verify = subprocess.run(
            command,
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(verify.returncode, 0, verify.stderr or verify.stdout)
        payload = json.loads(verify.stdout)
        self.assertEqual(payload["schema"], "isaac.audit.verify.v1")
        self.assertTrue(payload["valid"])

        lines = audit.AUDIT_PATH.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[0])
        tampered["detail"] = "changed"
        lines[0] = json.dumps(tampered)
        audit.AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rejected = subprocess.run(
            command,
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(rejected.returncode, 5, rejected.stderr or rejected.stdout)
        self.assertFalse(json.loads(rejected.stdout)["valid"])


class ConstitutionProvenanceTest(unittest.TestCase):
    """D3: Verfassungsinhalt ist an Save-Events und Privilege-Entscheidungen gebunden."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self._old_audit_path = audit.AUDIT_PATH
        self._old_seal_path = audit.AUDIT_SEAL_PATH
        audit.AUDIT_PATH = root / "audit.jsonl"
        audit.AUDIT_SEAL_PATH = root / "audit.jsonl.seal.json"
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False
        os.environ.pop("ISAAC_AUDIT_RAW", None)
        self._old_constitution = constitution_module._constitution
        constitution_module._constitution = None
        self._gate = get_gate()
        self._old_gate_fn = self._gate._audit_fn

    def tearDown(self):
        constitution_module._constitution = self._old_constitution
        self._gate.set_audit_fn(self._old_gate_fn)
        audit.AUDIT_PATH = self._old_audit_path
        audit.AUDIT_SEAL_PATH = self._old_seal_path
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False

    def test_d3_content_hash_detects_change_without_version_bump(self):
        path = Path(self._tmp.name) / "constitution.json"
        constitution = Constitution(path)
        before = constitution.content_hash()
        self.assertEqual(len(before), 64)
        self.assertEqual(constitution.content_hash(), before)

        changed = json.loads(json.dumps(constitution.data))
        changed["principles"][0]["description"] += " (Teständerung)"
        constitution._save(changed)

        self.assertEqual(constitution.version(), "1.0.0")
        self.assertNotEqual(constitution.content_hash(), before)
        self.assertEqual(constitution.summary()["sha256"], constitution.content_hash())

        save_events = [
            entry
            for entry in AuditLog.read_from_disk(100)
            if entry.get("aktion") == "save" and entry.get("caller") == "Constitution"
        ]
        self.assertTrue(save_events)
        self.assertEqual(
            save_events[-1]["constitution_sha256"], constitution.content_hash()
        )

    def test_d3_privilege_decision_carries_constitution_provenance(self):
        constitution_module._constitution = Constitution(
            Path(self._tmp.name) / "constitution.json"
        )
        expected_hash = constitution_module.get_constitution().content_hash()
        events: list[dict] = []
        self._gate.set_audit_fn(events.append)

        allowed, reason = self._gate.authorize(
            "read_memory",
            PrivCtx(
                caller="test",
                level=Level.TASK,
                r_trace="D3 constitution provenance test trace",
            ),
        )
        self.assertTrue(allowed, reason)
        self.assertEqual(events[-1]["constitution_version"], "1.0.0")
        self.assertEqual(events[-1]["constitution_sha256"], expected_hash)


class MCPPauseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_audit_path = audit.AUDIT_PATH
        self._old_seal_path = audit.AUDIT_SEAL_PATH
        audit.AUDIT_PATH = Path(self._tmp.name) / "audit.jsonl"
        audit.AUDIT_SEAL_PATH = Path(self._tmp.name) / "audit.jsonl.seal.json"
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False
        self._gate = get_gate()
        self._old_paused = self._gate._paused
        self._gate._paused = False
        self._old_env = {
            key: os.environ.get(key)
            for key in ("ISAAC_MCP_API_KEY", "ISAAC_MCP_ALLOW_WRITE")
        }
        os.environ.pop("ISAAC_MCP_API_KEY", None)
        os.environ.pop("ISAAC_MCP_ALLOW_WRITE", None)

    def tearDown(self):
        self._gate._paused = self._old_paused
        audit.AUDIT_PATH = self._old_audit_path
        audit.AUDIT_SEAL_PATH = self._old_seal_path
        AuditLog._buffer = []
        AuditLog._raw_mode_announced = False
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_remote_bearer_is_blocked_but_loopback_bearer_stays_owner_path(self):
        os.environ["ISAAC_MCP_API_KEY"] = "test-secret"
        service = IsaacMCPService()
        self._gate._paused = True

        ok, reason = service.authenticate_http(
            {"Authorization": "Bearer test-secret"}, "203.0.113.10"
        )
        self.assertFalse(ok)
        self.assertEqual(reason, PAUSED_REASON)

        ok, reason = service.authenticate_http(
            {"Authorization": "Bearer test-secret"}, "127.0.0.1"
        )
        self.assertTrue(ok, reason)

        self._gate._paused = False
        ok, reason = service.authenticate_http(
            {"Authorization": "Bearer test-secret"}, "203.0.113.10"
        )
        self.assertTrue(ok, reason)

    def test_anonymous_loopback_is_blocked_while_paused(self):
        service = IsaacMCPService()
        self._gate._paused = True
        ok, reason = service.authenticate_http({}, "127.0.0.1")
        self.assertFalse(ok)
        self.assertEqual(reason, PAUSED_REASON)

    def test_invoke_requires_owner_path_for_pause_bypass(self):
        class Registry:
            def __init__(self):
                self.calls = 0

            def tools(self):
                return []

            def invoke_tool(self, name, arguments, **kwargs):
                self.calls += 1
                return {"ok": True, "output": "ok"}

        registry = Registry()
        service = IsaacMCPService(registry)
        self._gate._paused = True
        blocked = service.invoke("isaac.query_memory", {"query": "x"})
        self.assertFalse(blocked["ok"])
        self.assertIn("pause", blocked["error"].lower())
        self.assertEqual(registry.calls, 0)

        allowed = service.invoke(
            "isaac.query_memory", {"query": "x"}, owner_path=True
        )
        self.assertTrue(allowed["ok"])
        self.assertEqual(registry.calls, 1)

    def test_real_registry_owner_path_passes_pause_but_not_remote(self):
        from mcp_registry import MCPRegistry

        registry = MCPRegistry()
        registry.register_tool(
            "isaac.query_memory",
            {"description": "test read", "inputSchema": {"type": "object"}},
            handler=lambda **kwargs: {"ok": True, "output": "ok"},
        )
        service = IsaacMCPService(registry)
        self._gate._paused = True

        blocked = service.invoke("isaac.query_memory", {"query": "x"})
        self.assertFalse(blocked["ok"])
        allowed = service.invoke(
            "isaac.query_memory", {"query": "x"}, owner_path=True
        )
        self.assertTrue(allowed["ok"], allowed)

    def test_http_pause_returns_423_and_loopback_owner_stays_available(self):
        from app import app

        os.environ["ISAAC_MCP_API_KEY"] = "test-secret"
        self._gate._paused = True
        client = app.test_client()

        remote = client.get(
            "/api/mcp/tools",
            headers={"Authorization": "Bearer test-secret"},
            environ_base={"REMOTE_ADDR": "203.0.113.10"},
        )
        self.assertEqual(remote.status_code, 423)

        loopback = client.get(
            "/api/mcp/tools",
            headers={"Authorization": "Bearer test-secret"},
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
        )
        self.assertEqual(loopback.status_code, 200)

    def test_auth_decision_record_is_structured_and_token_free(self):
        from app import app

        client = app.test_client()
        response = client.get(
            "/api/mcp/tools", environ_base={"REMOTE_ADDR": "127.0.0.1"}
        )
        self.assertEqual(response.status_code, 200)
        entry = [
            item
            for item in AuditLog.read_from_disk(200)
            if item.get("aktion") == "auth_decision"
        ][-1]
        for field in (
            "request_id",
            "auth_method",
            "remote_label",
            "tool",
            "scope",
            "allowed",
            "reason_code",
            "policy_version",
            "latency_ms",
        ):
            self.assertIn(field, entry)
        self.assertTrue(entry["allowed"])
        self.assertEqual(entry["auth_method"], "loopback")
        self.assertEqual(entry["remote_label"], "loopback")
        self.assertEqual(entry["reason_code"], "ok")
        self.assertEqual(entry["policy_version"], "mcp-auth.v1")
        self.assertIsInstance(entry["latency_ms"], int)
        self.assertTrue(entry["request_id"])

    def test_auth_decision_record_for_rejected_and_paused_requests(self):
        from app import app

        os.environ["ISAAC_MCP_API_KEY"] = "test-secret"
        client = app.test_client()

        rejected = client.get(
            "/api/mcp/tools",
            headers={"Authorization": "Bearer wrong-secret"},
            environ_base={"REMOTE_ADDR": "203.0.113.10"},
        )
        self.assertEqual(rejected.status_code, 401)
        entry = [
            item
            for item in AuditLog.read_from_disk(200)
            if item.get("aktion") == "auth_decision"
        ][-1]
        self.assertFalse(entry["allowed"])
        self.assertEqual(entry["auth_method"], "bearer")
        self.assertEqual(entry["remote_label"], "remote")
        self.assertEqual(entry["reason_code"], "invalid_credentials")
        raw = audit.AUDIT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("wrong-secret", raw)
        self.assertNotIn("test-secret", raw)

        self._gate._paused = True
        paused = client.get(
            "/api/mcp/tools",
            headers={"Authorization": "Bearer test-secret"},
            environ_base={"REMOTE_ADDR": "203.0.113.10"},
        )
        self.assertEqual(paused.status_code, 423)
        paused_entry = [
            item
            for item in AuditLog.read_from_disk(200)
            if item.get("aktion") == "auth_decision"
        ][-1]
        self.assertFalse(paused_entry["allowed"])
        self.assertEqual(paused_entry["reason_code"], "isaac_paused")

    def test_pause_and_resume_are_audited(self):
        from audit import setup_privilege_audit

        setup_privilege_audit()
        self._gate.pause(steffen_ctx("MCP pause gate test trace"))
        self._gate.resume(steffen_ctx("MCP resume gate test trace"))
        entries = AuditLog.read_from_disk(100)
        pause_events = [
            entry for entry in entries
            if entry.get("typ") == "privilege" and entry.get("aktion") == "pause_isaac"
        ]
        resume_events = [
            entry for entry in entries
            if entry.get("typ") == "privilege" and entry.get("aktion") == "resume_isaac"
        ]
        self.assertTrue(pause_events)
        self.assertTrue(resume_events)
        self.assertTrue(pause_events[-1].get("erlaubt"))
        self.assertTrue(resume_events[-1].get("erlaubt"))


if __name__ == "__main__":
    unittest.main()
