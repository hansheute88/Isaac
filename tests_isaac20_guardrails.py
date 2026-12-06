from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis (Zyklus 17)


import asyncio
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import watchdog as watchdog_module
from isaac_guardrails import (
    GuardrailController,
    GuardrailState,
    InterventionType,
    verification_result,
)
from watchdog import ProviderBlacklist, ProviderStats


class _IsolatedQuarantineState:
    """Hält die Quarantäne-Persistenz aus dem echten data/ heraus."""

    def setUp(self):
        super().setUp()
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.quarantine_path = Path(tmpdir.name) / "guardrail_quarantine.json"
        patcher = patch.object(
            watchdog_module, "QUARANTINE_STATE_PATH", self.quarantine_path
        )
        patcher.start()
        self.addCleanup(patcher.stop)


class FakeBlacklist:
    def __init__(self):
        self.quarantined = []
        self.verified = []

    def quarantine(self, provider, *, reason="", source_event_id=""):
        self.quarantined.append((provider, reason, source_event_id))

    def verify_quarantine(self, provider):
        self.verified.append(provider)
        return True


class TestGuardrailRuntimeRecovery(_IsolatedQuarantineState, unittest.TestCase):
    """D4: Quarantäne endet nur über explizite, probe-verifizierte Recovery."""

    def _quarantined_blacklist(self):
        blacklist = object.__new__(ProviderBlacklist)
        blacklist._stats = {"groq": ProviderStats("groq")}
        blacklist.quarantine(
            "groq", reason="safety_critical_failure", source_event_id="evt-quarantine"
        )
        blacklist._stats["groq"].guardrail_quarantined_at = 0.0  # Cooldown überspringen
        return blacklist

    def test_auto_recovery_releases_after_successful_probe(self):
        from watchdog import TaskWatchdog

        blacklist = self._quarantined_blacklist()
        controller = GuardrailController(blacklist)

        with patch.dict(os.environ, {"ISAAC_GUARDRAIL_AUTO_RECOVERY": "1"}):
            outcomes = asyncio.run(
                TaskWatchdog()._maybe_recover_quarantined_providers(
                    blacklist=blacklist,
                    controller=controller,
                    probe_resolver=lambda provider: (lambda: True),
                )
            )

        self.assertEqual(outcomes, {"groq": GuardrailState.VERIFIED.value})
        self.assertFalse(blacklist.is_quarantined("groq"))

    def test_auto_recovery_failed_probe_keeps_quarantine(self):
        from watchdog import TaskWatchdog

        blacklist = self._quarantined_blacklist()
        controller = GuardrailController(blacklist)

        with patch.dict(os.environ, {"ISAAC_GUARDRAIL_AUTO_RECOVERY": "1"}):
            outcomes = asyncio.run(
                TaskWatchdog()._maybe_recover_quarantined_providers(
                    blacklist=blacklist,
                    controller=controller,
                    probe_resolver=lambda provider: (lambda: False),
                )
            )

        self.assertEqual(outcomes, {"groq": GuardrailState.FAILED.value})
        self.assertTrue(blacklist.is_quarantined("groq"))

    def test_auto_recovery_is_opt_in(self):
        from watchdog import TaskWatchdog

        blacklist = self._quarantined_blacklist()

        with patch.dict(os.environ, {"ISAAC_GUARDRAIL_AUTO_RECOVERY": "0"}):
            outcomes = asyncio.run(
                TaskWatchdog()._maybe_recover_quarantined_providers(
                    blacklist=blacklist,
                    controller=GuardrailController(blacklist),
                    probe_resolver=lambda provider: (lambda: True),
                )
            )

        self.assertEqual(outcomes, {})
        self.assertTrue(blacklist.is_quarantined("groq"))

    def test_cooldown_prevents_immediate_recovery_attempt(self):
        from watchdog import TaskWatchdog

        blacklist = self._quarantined_blacklist()
        blacklist._stats["groq"].guardrail_quarantined_at = time.monotonic()

        with patch.dict(os.environ, {"ISAAC_GUARDRAIL_AUTO_RECOVERY": "1"}):
            outcomes = asyncio.run(
                TaskWatchdog()._maybe_recover_quarantined_providers(
                    blacklist=blacklist,
                    controller=GuardrailController(blacklist),
                    probe_resolver=lambda provider: (lambda: True),
                )
            )

        self.assertEqual(outcomes, {})
        self.assertTrue(blacklist.is_quarantined("groq"))


class TestIsaac20Guardrails(_IsolatedQuarantineState, unittest.TestCase):
    def test_bug_non_boolean_verdict_is_not_verified(self):
        for verdict in ("false", "true", 1, None, {"ok": False}, ["failed"]):
            with self.subTest(verdict=verdict):
                decision = verification_result(
                    intervention_event_id="probe",
                    verified=verdict,
                    reason="claimed_success",
                )
                self.assertEqual(decision.state, GuardrailState.FAILED)
                self.assertEqual(decision.reason, "invalid_verification_result")

    def test_bug_direct_invalid_verification_keeps_persisted_quarantine(self):
        from audit import AuditLog

        blacklist = ProviderBlacklist(quarantine_path=self.quarantine_path)
        controller = GuardrailController(blacklist)
        for verdict in ("false", "true", 1, None, {"ok": False}, ["failed"]):
            with self.subTest(verdict=verdict):
                blacklist.quarantine("test-provider", source_event_id="failure")
                with patch("isaac_guardrails.AuditLog.action", wraps=AuditLog.action) as audit:
                    decision = controller.verify_provider(
                        provider="test-provider",
                        intervention_event_id="probe",
                        verified=verdict,
                    )
                self.assertEqual(decision.state, GuardrailState.FAILED)
                self.assertTrue(blacklist.is_quarantined("test-provider"))
                restored = ProviderBlacklist(quarantine_path=self.quarantine_path)
                self.assertTrue(restored.is_quarantined("test-provider"))
                verify_calls = [
                    call for call in audit.call_args_list
                    if call.args[:2] == ("Guardrail", "verify")
                ]
                self.assertEqual(len(verify_calls), 1)
                self.assertIs(verify_calls[0].kwargs["erfolg"], False)

    def test_bug_probe_payload_cannot_release_quarantine(self):
        blacklist = ProviderBlacklist(quarantine_path=self.quarantine_path)
        controller = GuardrailController(blacklist)
        for verdict in ("false", "true", 1, None, {"ok": False}, ["failed"]):
            with self.subTest(verdict=verdict):
                blacklist.quarantine("test-provider", source_event_id="failure")
                refs = {}
                decision = controller.recover_and_verify_provider(
                    provider="test-provider",
                    source_event_id="failure",
                    reason="test recovery",
                    recovery_action=lambda: None,
                    verification_probe=lambda: verdict,
                    causal_refs=refs,
                )
                self.assertEqual(decision.state, GuardrailState.FAILED)
                self.assertEqual(decision.reason, "invalid_verification_result")
                self.assertTrue(blacklist.is_quarantined("test-provider"))
                self.assertFalse(blacklist.is_available("test-provider"))
                self.assertTrue(refs["guardrail_recovery_event_id"])
                self.assertTrue(refs["guardrail_verification_event_id"])

    def test_bug_new_quarantine_during_probe_cannot_be_released(self):
        for source in ("repeated-event", ""):
            with self.subTest(source=source):
                blacklist = ProviderBlacklist(quarantine_path=self.quarantine_path)
                blacklist.quarantine("test-provider", source_event_id=source)
                original = blacklist.quarantine_generation("test-provider")
                controller = GuardrailController(blacklist)

                def probe():
                    # Deterministically reproduce a new intervention during I/O.
                    blacklist.quarantine("test-provider", source_event_id=source)
                    return True

                result = controller.recover_and_verify_provider(
                    provider="test-provider",
                    source_event_id=source,
                    reason="recovery",
                    recovery_action=lambda: None,
                    verification_probe=probe,
                )
                self.assertEqual(result.state, GuardrailState.FAILED)
                self.assertEqual(result.reason, "quarantine_changed_during_verification")
                self.assertNotEqual(blacklist.quarantine_generation("test-provider"), original)
                self.assertTrue(blacklist.is_quarantined("test-provider"))
                self.assertFalse(blacklist.is_available("test-provider"))
                restored = ProviderBlacklist(quarantine_path=self.quarantine_path)
                self.assertTrue(restored.is_quarantined("test-provider"))
                self.assertEqual(
                    restored.quarantine_generation("test-provider"),
                    blacklist.quarantine_generation("test-provider"),
                )

    def test_bug_first_quarantine_during_recovery_action_is_preserved(self):
        blacklist = ProviderBlacklist(quarantine_path=self.quarantine_path)
        controller = GuardrailController(blacklist)
        result = controller.recover_and_verify_provider(
            provider="test-provider",
            source_event_id="temporary-failure",
            reason="recovery",
            recovery_action=lambda: blacklist.quarantine("test-provider"),
            verification_probe=lambda: True,
        )
        self.assertEqual(result.state, GuardrailState.FAILED)
        self.assertTrue(blacklist.is_quarantined("test-provider"))

    def test_recovery_without_quarantine_can_still_verify(self):
        blacklist = ProviderBlacklist(quarantine_path=self.quarantine_path)
        controller = GuardrailController(blacklist)
        result = controller.recover_and_verify_provider(
            provider="test-provider",
            source_event_id="temporary-failure",
            reason="recovery",
            recovery_action=lambda: None,
            verification_probe=lambda: True,
        )
        self.assertEqual(result.state, GuardrailState.VERIFIED)
        self.assertFalse(blacklist.is_quarantined("test-provider"))

    def test_safety_critical_failure_quarantines_existing_provider_authority(self):
        fake = FakeBlacklist()
        controller = GuardrailController(fake)

        decision = controller.intervene_provider(
            provider="test-provider",
            failed_event_id="failure-1",
            error="unsafe provider behavior",
            safety_critical=True,
            task_id="task-1",
        )

        self.assertEqual(decision.state, GuardrailState.QUARANTINED)
        self.assertEqual(decision.intervention, InterventionType.QUARANTINE)
        self.assertEqual(fake.quarantined[0][0], "test-provider")
        self.assertEqual(fake.quarantined[0][2], "failure-1")

    def test_quarantine_requires_explicit_verification_for_release(self):
        stats = ProviderStats("test-provider")
        blacklist = object.__new__(ProviderBlacklist)
        blacklist._stats = {"test-provider": stats}

        blacklist.quarantine(
            "test-provider",
            reason="safety_critical_failure",
            source_event_id="failure-2",
        )
        self.assertTrue(blacklist.is_quarantined("test-provider"))
        self.assertFalse(blacklist.is_available("test-provider"))
        self.assertEqual(blacklist.ranked_providers(), [])

        blacklist.verify_quarantine("test-provider")
        self.assertFalse(blacklist.is_quarantined("test-provider"))
        self.assertTrue(blacklist.is_available("test-provider"))
        self.assertEqual(blacklist.ranked_providers(), ["test-provider"])

    def test_verification_transitions_to_verified(self):
        fake = FakeBlacklist()
        controller = GuardrailController(fake)

        intervention = controller.intervene_provider(
            provider="test-provider",
            failed_event_id="failure-3",
            error="fault",
            safety_critical=True,
        )
        event_id = controller.last_intervention_event_id("provider:test-provider")
        self.assertTrue(event_id)

        verified = controller.verify_provider(
            provider="test-provider",
            intervention_event_id=event_id,
            verified=True,
            reason="safe verification passed",
        )

        self.assertEqual(intervention.state, GuardrailState.QUARANTINED)
        self.assertEqual(verified.state, GuardrailState.VERIFIED)
        self.assertEqual(fake.verified, ["test-provider"])

    def test_noncritical_failure_enters_degraded_recovery_path(self):
        fake = FakeBlacklist()
        controller = GuardrailController(fake)

        decision = controller.intervene_provider(
            provider="test-provider",
            failed_event_id="failure-4",
            error="temporary timeout",
            safety_critical=False,
        )
        self.assertEqual(decision.state, GuardrailState.DEGRADED)
        self.assertEqual(decision.intervention, InterventionType.RECOVER)
        self.assertEqual(fake.quarantined, [])

        recovery_event = controller.begin_recovery(
            resource="provider:test-provider",
            source_event_id="failure-4",
            reason="fallback provider selected",
        )
        self.assertTrue(recovery_event)
        self.assertEqual(
            controller.state("provider:test-provider"),
            GuardrailState.RECOVERING,
        )

    def test_recovery_requires_controlled_probe_before_release(self):
        fake = FakeBlacklist()
        controller = GuardrailController(fake)
        controller.intervene_provider(
            provider="test-provider",
            failed_event_id="failure-d3-success",
            error="critical fault",
            safety_critical=True,
        )
        refs = {}
        recovered = []
        decision = controller.recover_and_verify_provider(
            provider="test-provider",
            source_event_id="failure-d3-success",
            reason="safe provider reset",
            recovery_action=lambda: recovered.append("reset"),
            verification_probe=lambda: True,
            task_id="task-d3-success",
            causal_refs=refs,
        )
        self.assertEqual(recovered, ["reset"])
        self.assertEqual(decision.state, GuardrailState.VERIFIED)
        self.assertEqual(fake.verified, ["test-provider"])
        self.assertTrue(refs["guardrail_recovery_event_id"])
        self.assertTrue(refs["guardrail_verification_event_id"])

    def test_failed_probe_keeps_quarantine_and_enters_failed_state(self):
        fake = FakeBlacklist()
        controller = GuardrailController(fake)
        controller.intervene_provider(
            provider="test-provider",
            failed_event_id="failure-d3-fail",
            error="critical fault",
            safety_critical=True,
        )
        refs = {}
        decision = controller.recover_and_verify_provider(
            provider="test-provider",
            source_event_id="failure-d3-fail",
            reason="safe provider reset",
            recovery_action=lambda: None,
            verification_probe=lambda: False,
            task_id="task-d3-fail",
            causal_refs=refs,
        )
        self.assertEqual(decision.state, GuardrailState.FAILED)
        self.assertEqual(fake.verified, [])
        self.assertTrue(refs["guardrail_recovery_event_id"])
        self.assertTrue(refs["guardrail_verification_event_id"])

    def test_watchdog_high_risk_hang_routes_to_quarantine(self):
        from executor import Task, TaskType
        from watchdog import TaskWatchdog

        class FakeController:
            def __init__(self):
                self.calls = []

            def intervene_provider(self, **kwargs):
                self.calls.append(kwargs)
                from isaac_guardrails import GuardrailDecision
                return GuardrailDecision(
                    GuardrailState.QUARANTINED,
                    InterventionType.QUARANTINE,
                    "safety_critical_failure",
                    kwargs.get("failed_event_id", ""),
                    True,
                )

        class FakeExecutor:
            def __init__(self):
                self._running = set()

            async def submit(self, task):
                return True

            def resume_task(self, task_id):
                return False

        fake_controller = FakeController()
        task = Task(
            id="watchdog-critical",
            typ=TaskType.CODE,
            prompt="critical task",
            beschreibung="watchdog guardrail",
            provider="unsafe-provider",
            risk_level="critical",
        )
        watchdog = TaskWatchdog()
        watchdog.set_executor(FakeExecutor())

        with patch("memory.get_memory") as get_memory,              patch("task_checkpoint.is_resumable_state", return_value=False),              patch("isaac_guardrails.get_guardrail_controller", return_value=fake_controller):
            get_memory.return_value.get_latest_checkpoint.return_value = None
            import asyncio
            asyncio.run(watchdog._handle_hang(task, 301.0))

        self.assertEqual(len(fake_controller.calls), 1)
        self.assertEqual(fake_controller.calls[0]["provider"], "unsafe-provider")
        self.assertTrue(fake_controller.calls[0]["safety_critical"])
        self.assertEqual(task.causal_refs.get("guardrail_source_event_id") != "", True)


class TestQuarantinePersistence(_IsolatedQuarantineState, unittest.TestCase):
    """Eine Safety-Quarantäne überlebt den Prozess-Neustart statt still zu verfallen."""

    def _blacklist(self):
        return ProviderBlacklist(quarantine_path=self.quarantine_path)

    def test_quarantine_survives_restart(self):
        first = self._blacklist()
        first.quarantine(
            "groq", reason="safety_critical_failure", source_event_id="evt-restart"
        )

        second = self._blacklist()

        self.assertTrue(second.is_quarantined("groq"))
        stats = second._get("groq")
        self.assertEqual(stats.guardrail_reason, "safety_critical_failure")
        self.assertEqual(stats.guardrail_event_id, "evt-restart")
        self.assertTrue(stats.guardrail_quarantined_since)
        self.assertGreater(stats.guardrail_quarantined_at, 0.0)
        self.assertFalse(second.is_available("groq"))
        self.assertNotIn("groq", second.ranked_providers())

    def test_release_persists_across_restart(self):
        first = self._blacklist()
        first.quarantine(
            "groq", reason="safety_critical_failure", source_event_id="evt-release"
        )
        first.verify_quarantine("groq")

        second = self._blacklist()

        self.assertFalse(second.is_quarantined("groq"))
        self.assertTrue(second.is_available("groq"))
        payload = json.loads(self.quarantine_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["providers"], {})

    def test_corrupt_state_file_does_not_break_startup(self):
        self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
        self.quarantine_path.write_text("{kaputt", encoding="utf-8")

        blacklist = self._blacklist()
        self.assertEqual(blacklist.quarantined_providers(), [])

        blacklist.quarantine("groq", reason="safety_critical_failure")
        self.assertTrue(self._blacklist().is_quarantined("groq"))

    def test_invalid_utf8_state_file_does_not_break_startup(self):
        self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
        self.quarantine_path.write_bytes(b"\xff\xfe{kaputt")

        blacklist = self._blacklist()

        self.assertEqual(blacklist.quarantined_providers(), [])
        blacklist.quarantine("groq", reason="safety_critical_failure")
        self.assertTrue(self._blacklist().is_quarantined("groq"))

    def test_invalid_entries_are_skipped_but_valid_ones_restored(self):
        self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
        self.quarantine_path.write_text(
            json.dumps(
                {
                    "providers": {
                        "groq": {"reason": "safety_critical_failure"},
                        "": {"reason": "leer"},
                        "broken": "kein-dict",
                    }
                }
            ),
            encoding="utf-8",
        )

        blacklist = self._blacklist()

        self.assertEqual(blacklist.quarantined_providers(), ["groq"])

    def test_restored_quarantine_keeps_recovery_cooldown(self):
        from watchdog import TaskWatchdog

        self._blacklist().quarantine("groq", reason="safety_critical_failure")
        restored = self._blacklist()

        with patch.dict(os.environ, {"ISAAC_GUARDRAIL_AUTO_RECOVERY": "1"}):
            outcomes = asyncio.run(
                TaskWatchdog()._maybe_recover_quarantined_providers(
                    blacklist=restored,
                    controller=GuardrailController(restored),
                    probe_resolver=lambda provider: (lambda: True),
                )
            )

        self.assertEqual(outcomes, {})
        self.assertTrue(restored.is_quarantined("groq"))

    def test_write_failure_keeps_quarantine_in_effect(self):
        blacklist = self._blacklist()

        with patch.object(
            watchdog_module, "atomic_write_json", side_effect=OSError("disk full")
        ):
            blacklist.quarantine("groq", reason="safety_critical_failure")

        self.assertTrue(blacklist.is_quarantined("groq"))
        self.assertFalse(blacklist.is_available("groq"))


class TestGuardrailProbeUsesRuntimeConfig(unittest.TestCase):
    """Die Recovery-Probe prüft die aktive Provider-Konfiguration, nicht ENV-Defaults."""

    def _provider(self, **overrides):
        from config import ProviderConfig

        values = {
            "provider_id": "groq_custom",
            "display_name": "Groq Custom",
            "provider_type": "openai_compat",
            "api_key": "secret-from-store",
            "base_url": "https://custom.example/v1",
            "model": "custom-model",
            "rpm": 60,
            "tpm": 60000,
        }
        values.update(overrides)
        return ProviderConfig(**values)

    def test_probe_uses_configured_endpoint_and_key(self):
        from types import SimpleNamespace

        cfg = self._provider()
        with patch.object(
            watchdog_module,
            "get_config",
            return_value=SimpleNamespace(providers={"groq_custom": cfg}),
        ), patch("key_health.probe_url", return_value={"status": "ok"}) as probe:
            resolver = watchdog_module._default_probe_resolver("groq_custom")
            self.assertIsNotNone(resolver)
            self.assertTrue(resolver())

        url, headers = probe.call_args.args
        self.assertEqual(url, "https://custom.example/v1/models")
        self.assertEqual(headers["Authorization"], "Bearer secret-from-store")

    def test_unknown_provider_leaves_quarantine_unverifiable(self):
        from types import SimpleNamespace

        cfg = self._provider(provider_id="groq")
        with patch.object(
            watchdog_module,
            "get_config",
            return_value=SimpleNamespace(providers={"groq": cfg}),
        ):
            self.assertIsNone(watchdog_module._default_probe_resolver("groq_custom"))

    def test_keyless_local_openai_provider_can_be_probed_without_auth_header(self):
        from types import SimpleNamespace

        cfg = self._provider(api_key="", base_url="http://127.0.0.1:8080/v1")
        with patch.object(
            watchdog_module, "get_config",
            return_value=SimpleNamespace(providers={"groq_custom": cfg}),
        ), patch("key_health.probe_url", return_value={"status": "ok"}) as probe:
            resolver = watchdog_module._default_probe_resolver("groq_custom")
            self.assertIsNotNone(resolver)
            self.assertTrue(resolver())
        self.assertEqual(probe.call_args.args, ("http://127.0.0.1:8080/v1/models", {}))

    def test_provider_without_key_cannot_be_probed(self):
        from types import SimpleNamespace

        cfg = self._provider(api_key="")
        with patch.object(
            watchdog_module,
            "get_config",
            return_value=SimpleNamespace(providers={"groq_custom": cfg}),
        ):
            self.assertIsNone(watchdog_module._default_probe_resolver("groq_custom"))


if __name__ == "__main__":
    unittest.main()
