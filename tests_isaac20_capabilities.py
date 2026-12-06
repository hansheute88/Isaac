from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from isaac_capabilities import (
    Capability,
    CapabilityRequest,
    PersistentRWXRegistry,
    RWXPolicy,
    RWXRegistry,
    build_persistent_registry,
    capability_from_legacy_action,
    evaluate_with_audit,
)


class TestIsaac20CapabilityLiveEvidence(unittest.TestCase):
    """Live-Pfad: ohne Deklaration wird R/W/X beratend auditiert, nie blockierend."""

    def _search_task(self):
        from executor import TaskType, get_executor

        executor = get_executor()
        return executor.create_task(
            typ=TaskType.SEARCH,
            prompt="Suche: Wetter Berlin",
            beschreibung="Suche: Wetter Berlin",
        )

    def test_undeclared_tool_capability_is_advisory(self):
        from executor import get_executor

        executor = get_executor()
        # Persistierte Policies dürfen dieses Live-Evidenz-Test nicht verändern.
        executor.rwx_registry = RWXRegistry()
        task = self._search_task()

        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "0", "ISAAC_RWX_ADVISORY": "1"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search", "name": "web_search"}
            )

        self.assertIsNone(block)
        entries = [
            entry for entry in task.decision_trace.entries
            if entry.event == "tool_execution_capability"
        ]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].data["mode"], "advisory")
        self.assertFalse(entries[0].data["declared"])
        self.assertFalse(entries[0].data["allowed"])
        self.assertIn("tool_capability_advisory_trace_event_id", task.causal_refs)

    def test_declared_and_denied_tool_capability_still_blocks(self):
        from executor import get_executor

        executor = get_executor()
        task = self._search_task()
        task.required_capabilities.append(
            {"resource": "tool:web_search", "capability": "execute", "reason": "test"}
        )

        block = executor._check_tool_execution_capability(
            task, {"identifier": "web_search", "name": "web_search"}
        )

        self.assertIsNotNone(block)
        self.assertIn("R/W/X blockiert", block)


class TestIsaac20CapabilityEnforcementOptIn(unittest.TestCase):
    """Vorschlag 3: R/W/X-Durchsetzung im Live-Pfad ist opt-in (ISAAC_RWX_ENFORCE=1)."""

    def _executor_and_task(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        task = Task(
            id="rwx-enforce",
            typ=TaskType.SEARCH,
            prompt="Suche: Wetter Berlin",
            beschreibung="opt-in enforcement",
        )
        return executor, task

    def _tool_entries(self, task):
        return [
            entry for entry in task.decision_trace.entries
            if entry.event == "tool_execution_capability"
        ]

    def test_enabled_enforcement_blocks_implicit_deny(self):
        executor, task = self._executor_and_task()

        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "1", "ISAAC_RWX_ADVISORY": "1"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search", "name": "web_search"}
            )

        self.assertIn("R/W/X blockiert", block)
        entries = self._tool_entries(task)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].data["mode"], "enforced")
        self.assertFalse(entries[0].data["declared"])
        self.assertFalse(entries[0].data["allowed"])
        self.assertIn("tool_capability_trace_event_id", task.causal_refs)

    def test_enabled_enforcement_allows_explicit_execute_policy(self):
        executor, task = self._executor_and_task()
        executor.set_capability_policy(
            RWXPolicy("tool:web_search", execute=True, source="owner-policy")
        )

        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "1", "ISAAC_RWX_ADVISORY": "1"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search", "name": "web_search"}
            )

        self.assertIsNone(block)
        entries = self._tool_entries(task)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].data["mode"], "enforced")
        self.assertTrue(entries[0].data["allowed"])
        self.assertEqual(entries[0].data["policy_source"], "owner-policy")

    def test_disabled_enforcement_stays_advisory(self):
        executor, task = self._executor_and_task()

        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "0", "ISAAC_RWX_ADVISORY": "1"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search", "name": "web_search"}
            )

        self.assertIsNone(block)
        entries = self._tool_entries(task)
        self.assertEqual(entries[0].data["mode"], "advisory")
        self.assertIn("tool_capability_advisory_trace_event_id", task.causal_refs)

    def test_advisory_opt_out_disables_evaluation_without_enforcement(self):
        executor, task = self._executor_and_task()

        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "0", "ISAAC_RWX_ADVISORY": "0"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search", "name": "web_search"}
            )

        self.assertIsNone(block)
        self.assertEqual(self._tool_entries(task), [])
        self.assertNotIn("tool_capability_advisory_trace_event_id", task.causal_refs)


class TestIsaac20Capabilities(unittest.TestCase):
    def test_bug_only_boolean_true_grants_each_runtime_capability(self):
        for cap in Capability:
            for value in ("false", "true", 1, 0, None, [], ["grant"], {"allowed": False}):
                with self.subTest(capability=cap.value, value=value):
                    registry = RWXRegistry()
                    registry.set_policy(
                        RWXPolicy("tool:probe", **{cap.value: value}, source="test")
                    )
                    decision = registry.evaluate(
                        CapabilityRequest("tool:probe", cap)
                    )
                    self.assertIs(decision.allowed, False)
                    self.assertIs(decision.as_dict()["allowed"], False)

    def test_bug_truthy_execute_policy_cannot_pass_tool_boundary(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        executor.set_capability_policy(
            RWXPolicy("tool:web_search", execute="false", source="test")
        )
        task = Task(
            id="rwx-malformed-grant",
            typ=TaskType.RESEARCH,
            prompt="Suche Informationen",
            beschreibung="Ungültiger Grant",
            required_capabilities=["execute:tool:web_search"],
        )
        with patch.dict(os.environ, {"ISAAC_RWX_ENFORCE": "1"}):
            block = executor._check_tool_execution_capability(
                task, {"identifier": "web_search"}
            )
        self.assertIn("R/W/X blockiert", block)
        decision = task.decision_trace.entries[-1].data
        self.assertIs(decision["allowed"], False)
        self.assertEqual(decision["mode"], "enforced")

    def test_default_is_implicit_deny(self):
        decision = RWXRegistry().evaluate(
            CapabilityRequest("filesystem:/workspace", Capability.WRITE)
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.policy_source, "implicit-deny")

    def test_explicit_read_write_without_execute(self):
        registry = RWXRegistry()
        registry.set_policy(
            RWXPolicy(
                resource="filesystem:/workspace",
                read=True,
                write=True,
                execute=False,
                source="test",
            )
        )
        self.assertTrue(
            registry.evaluate(
                CapabilityRequest("filesystem:/workspace", "read")
            ).allowed
        )
        self.assertTrue(
            registry.evaluate(
                CapabilityRequest("filesystem:/workspace", "write")
            ).allowed
        )
        self.assertFalse(
            registry.evaluate(
                CapabilityRequest("filesystem:/workspace", "execute")
            ).allowed
        )

    def test_decision_contains_audit_relevant_evidence(self):
        registry = RWXRegistry()
        registry.set_policy(
            RWXPolicy("tool:browser", execute=True, source="owner-policy", version=3)
        )
        decision = registry.evaluate(
            CapabilityRequest(
                "tool:browser",
                Capability.EXECUTE,
                principal="task:123",
                reason="open requested page",
                task_id="123",
            )
        )
        data = decision.as_dict()
        self.assertTrue(data["allowed"])
        self.assertEqual(data["policy_source"], "owner-policy")
        self.assertEqual(data["policy_version"], 3)
        self.assertEqual(data["task_id"], "123")

    def test_evaluate_with_audit_returns_same_decision(self):
        registry = RWXRegistry()
        registry.set_policy(RWXPolicy("tool:browser", execute=True, source="test"))
        decision = evaluate_with_audit(
            registry,
            CapabilityRequest("tool:browser", "execute", task_id="audit-test"),
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.task_id, "audit-test")

    def test_executor_enforces_declared_capability(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        task = Task(
            id="rwx-test",
            typ=TaskType.FILE,
            prompt="write test file",
            beschreibung="R/W/X regression",
            required_capabilities=[
                {"resource": "filesystem:/workspace", "capability": "write"}
            ],
        )
        self.assertIn("R/W/X blockiert", executor._check_required_capabilities(task))

        executor.set_capability_policy(
            RWXPolicy("filesystem:/workspace", write=True, source="test")
        )
        self.assertIsNone(executor._check_required_capabilities(task))
        self.assertTrue(any(
            entry.event == "capability_decision"
            for entry in task.decision_trace.entries
        ))

    def test_tool_execution_boundary_denies_without_explicit_policy(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        task = Task(
            id="tool-rwx-deny",
            typ=TaskType.CODE,
            prompt="use protected tool",
            beschreibung="tool execution boundary",
            required_capabilities=[
                {"resource": "tool:protected-tool", "capability": "execute"}
            ],
        )
        error = executor._check_tool_execution_capability(
            task,
            {"identifier": "protected-tool", "name": "Protected"},
        )
        self.assertIn("R/W/X blockiert", error)
        self.assertTrue(any(
            entry.event == "tool_execution_capability"
            for entry in task.decision_trace.entries
        ))

    def test_tool_execution_boundary_allows_explicit_policy(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        executor.set_capability_policy(
            RWXPolicy("tool:protected-tool", execute=True, source="tool-policy")
        )
        task = Task(
            id="tool-rwx-allow",
            typ=TaskType.CODE,
            prompt="use protected tool",
            beschreibung="tool execution boundary",
            required_capabilities=[
                {"resource": "tool:protected-tool", "capability": "execute"}
            ],
        )
        self.assertIsNone(
            executor._check_tool_execution_capability(
                task,
                {"identifier": "protected-tool", "name": "Protected"},
            )
        )

    def test_string_declaration_enforces_execute_boundary(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        executor.set_capability_policy(
            RWXPolicy("tool:protected-tool", read=True, source="test")
        )
        task = Task(
            id="tool-rwx-string",
            typ=TaskType.CODE,
            prompt="use protected tool",
            beschreibung="string-form boundary",
            required_capabilities=["read:tool:protected-tool"],
        )

        error = executor._check_tool_execution_capability(
            task,
            {"identifier": "protected-tool", "name": "Protected"},
        )

        self.assertIn("R/W/X blockiert", error)
        entries = [
            entry for entry in task.decision_trace.entries
            if entry.event == "tool_execution_capability"
        ]
        self.assertEqual(len(entries), 1)
        self.assertTrue(entries[0].data["declared"])

    def test_string_declaration_passes_with_execute_grant(self):
        from executor import Executor, Task, TaskType

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        executor.set_capability_policy(
            RWXPolicy("tool:protected-tool", execute=True, source="test")
        )
        task = Task(
            id="tool-rwx-string-allow",
            typ=TaskType.CODE,
            prompt="use protected tool",
            beschreibung="string-form boundary",
            required_capabilities=["execute:tool:protected-tool"],
        )

        self.assertIsNone(
            executor._check_tool_execution_capability(
                task,
                {"identifier": "protected-tool", "name": "Protected"},
            )
        )

    def test_rwx_execute_grant_cannot_unlock_tool_policy_denied_tool(self):
        """R/W/X ist zusätzliche Schranke, keine Freigabe an tool_policy vorbei."""
        from executor import Executor, Task, TaskType
        from tool_policy import ToolDecisionReason, ToolPolicy

        executor = object.__new__(Executor)
        executor.rwx_registry = RWXRegistry()
        executor.set_capability_policy(
            RWXPolicy("tool:web_search", execute=True, source="owner-policy")
        )
        task = Task(
            id="rwx-vs-tool-policy",
            typ=TaskType.CHAT,
            prompt="Was ist 2+2?",
            beschreibung="normal chat must not trigger tools",
        )
        task.tool_policy = ToolPolicy(allow_tools=False)

        eligibility = executor._evaluate_tool_eligibility(task, task.prompt, 0)

        self.assertFalse(eligibility.eligible)
        self.assertEqual(
            eligibility.reason, ToolDecisionReason.BLOCKED_ALLOW_TOOLS_FALSE
        )
        self.assertFalse(any(
            entry.event == "tool_execution_capability"
            for entry in task.decision_trace.entries
        ))

    def test_legacy_mapping_is_additive(self):
        self.assertEqual(capability_from_legacy_action("file_read"), Capability.READ)
        self.assertEqual(capability_from_legacy_action("file_write"), Capability.WRITE)
        self.assertEqual(capability_from_legacy_action("system_command"), Capability.EXECUTE)


class TestRwxPolicyPersistence(unittest.TestCase):
    """A1: explizite Policies überleben den Neustart, defekter State erteilt nichts."""

    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.path = Path(tmpdir.name) / "rwx_policies.json"

    def test_explicit_policy_survives_restart(self):
        registry = RWXRegistry(path=self.path)
        registry.set_policy(
            RWXPolicy("tool:web_search", execute=True, source="owner-policy", version=2)
        )

        restored = build_persistent_registry(self.path)

        decision = restored.evaluate(
            CapabilityRequest("tool:web_search", Capability.EXECUTE)
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.policy_source, "owner-policy")
        self.assertEqual(decision.policy_version, 2)
        self.assertFalse(
            restored.evaluate(
                CapabilityRequest("tool:not-granted", Capability.EXECUTE)
            ).allowed
        )

    def test_bug_runtime_and_reloaded_policy_agree_on_invalid_grants(self):
        for value in ("false", "true", 1, {"allowed": False}):
            with self.subTest(value=value):
                registry = RWXRegistry(path=self.path)
                registry.set_policy(
                    RWXPolicy("tool:web_search", execute=value, source="test")
                )
                restored = build_persistent_registry(self.path)
                request = CapabilityRequest("tool:web_search", Capability.EXECUTE)
                self.assertIs(registry.evaluate(request).allowed, False)
                self.assertIs(restored.evaluate(request).allowed, False)

    def test_bug_resource_identity_is_preserved_across_restart(self):
        registry = RWXRegistry(path=self.path)
        registry.set_policy(
            RWXPolicy("tool:web_search ", execute=True, source="exact-resource")
        )
        restored = build_persistent_registry(self.path)
        for instance in (registry, restored):
            self.assertIs(
                instance.evaluate(CapabilityRequest("tool:web_search ", "execute")).allowed,
                True,
            )
            self.assertIs(
                instance.evaluate(CapabilityRequest("tool:web_search", "execute")).allowed,
                False,
            )

    def test_bug_nonfinite_policy_version_does_not_break_startup(self):
        self.path.write_text(
            '{"policies": [{"resource": "tool:probe", "version": 1e309, "execute": false}]}',
            encoding="utf-8",
        )
        restored = build_persistent_registry(self.path)
        decision = restored.evaluate(CapabilityRequest("tool:probe", "execute"))
        self.assertIs(decision.allowed, False)
        self.assertEqual(decision.policy_version, 1)

    def test_corrupt_state_file_starts_with_implicit_deny(self):
        self.path.write_text("{kaputt", encoding="utf-8")

        restored = build_persistent_registry(self.path)

        self.assertFalse(
            restored.evaluate(
                CapabilityRequest("tool:web_search", Capability.EXECUTE)
            ).allowed
        )

    def test_non_boolean_grant_does_not_widen_policy(self):
        self.path.write_text(
            json.dumps({
                "version": 1,
                "policies": [
                    {"resource": "tool:web_search", "execute": "true"},
                    {"resource": "", "execute": True},
                    "kaputt",
                ],
            }),
            encoding="utf-8",
        )

        restored = build_persistent_registry(self.path)

        self.assertFalse(
            restored.evaluate(
                CapabilityRequest("tool:web_search", Capability.EXECUTE)
            ).allowed
        )

    def test_missing_file_creates_no_state_until_a_policy_exists(self):
        registry = build_persistent_registry(self.path)

        self.assertFalse(self.path.exists())
        self.assertEqual(registry.path, self.path)

    def test_bug_legacy_rwx_grants_are_taken_over_once(self):
        """Beim Wechsel auf capabilities.json dürfen erteilte Rechte nicht verschwinden."""
        caps_path = self.path.with_name("capabilities.json")
        self.path.write_text(
            json.dumps({
                "version": 1,
                "policies": [
                    {
                        "resource": "tool:web_search",
                        "execute": True,
                        "source": "owner-policy",
                        "version": 3,
                    },
                    # Nur JSON-true ist eine Erteilung, auch beim Import.
                    {"resource": "tool:file_write", "write": "true"},
                ],
            }),
            encoding="utf-8",
        )

        migrated = PersistentRWXRegistry(caps_path)

        self.assertTrue(caps_path.exists())
        granted = migrated.evaluate(
            CapabilityRequest("tool:web_search", Capability.EXECUTE)
        )
        self.assertIs(granted.allowed, True)
        self.assertEqual(granted.policy_source, "owner-policy")
        self.assertEqual(granted.policy_version, 3)
        self.assertIs(
            migrated.evaluate(
                CapabilityRequest("tool:file_write", Capability.WRITE)
            ).allowed,
            False,
        )
        integrity = migrated.integrity_report()
        self.assertEqual(integrity["status"], "verified")
        self.assertEqual(integrity["revision"], 1)
        self.assertEqual(integrity["policy_count"], 2)

    def test_bug_legacy_grants_do_not_return_after_revocation(self):
        from governance_integrity import ALGORITHM, CANONICALIZATION, sha256_json

        caps_path = self.path.with_name("capabilities.json")
        self.path.write_text(
            json.dumps({
                "version": 1,
                "policies": [{"resource": "tool:web_search", "execute": True}],
            }),
            encoding="utf-8",
        )
        PersistentRWXRegistry(caps_path)

        # Owner-widerrufener Zustand: gültige v2-Datei ohne den alten Grant.
        caps_path.write_text(
            json.dumps({
                "schema": "isaac.rwx_registry.v2",
                "revision": 2,
                "policies": [],
                "integrity": {
                    "algorithm": ALGORITHM,
                    "canonicalization": CANONICALIZATION,
                    "policies_hash": sha256_json([]),
                    "policy_count": 0,
                    "revision": 2,
                },
            }),
            encoding="utf-8",
        )

        reopened = PersistentRWXRegistry(caps_path)

        self.assertTrue(self.path.exists())  # Legacy-Datei bleibt unangetastet.
        self.assertIs(
            reopened.evaluate(
                CapabilityRequest("tool:web_search", Capability.EXECUTE)
            ).allowed,
            False,
        )


if __name__ == "__main__":
    unittest.main()
