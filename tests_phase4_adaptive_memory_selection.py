"""Regression: Phase 4 adaptive memory selection (Abschnitt 19).

Each implemented factor is tested against a leave-one-out ablation. Policy
freshness stays a hard gate and is checked separately from scoring and from
tool authorization.
"""
from __future__ import annotations
import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR zeigt auf ein prozess-eigenes Temp-Verzeichnis

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ISAAC_DISABLE_VECTOR_MEMORY", "1")

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import memory as memory_module  # noqa: E402
import procedure_memory as pm  # noqa: E402
from memory import Memory  # noqa: E402

TERMS = ["suche", "wetter", "berlin", "vorhersage"]


def _ts(days_ago: float = 0.0) -> str:
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def _proc(**overrides):
    base = {
        "keywords": list(TERMS),
        "intent_hint": "suche wetter berlin vorhersage",
        "reliability": 0.8,
        "success_count": 5,
        "failure_count": 0,
        "degraded": False,
        "ts": _ts(0),
    }
    base.update(overrides)
    return base


class _Disabled:
    def __init__(self, *factors):
        self.factors = set(factors)

    def __enter__(self):
        self.old = set(pm.DISABLED_ADAPTIVE_FACTORS)
        pm.DISABLED_ADAPTIVE_FACTORS = set(self.factors)

    def __exit__(self, *exc):
        pm.DISABLED_ADAPTIVE_FACTORS = self.old


class TestAdaptiveFactors(unittest.TestCase):
    def test_relevance_factor_is_necessary(self):
        relevant = _proc(reliability=0.70, keywords=list(TERMS))
        irrelevant = _proc(reliability=0.95, keywords=["suche"])
        normal = {
            "rel": pm.procedure_selection_factors(relevant, terms=TERMS)["rank"],
            "irr": pm.procedure_selection_factors(irrelevant, terms=TERMS)["rank"],
        }
        self.assertGreater(normal["rel"], normal["irr"])
        with _Disabled("relevance"):
            without = {
                "rel": pm.procedure_selection_factors(relevant, terms=TERMS)["rank"],
                "irr": pm.procedure_selection_factors(irrelevant, terms=TERMS)["rank"],
            }
        self.assertGreater(without["irr"], without["rel"])

    def test_trust_cannot_be_replaced_by_relevance(self):
        low_trust_relevant = _proc(reliability=0.30, success_count=0, failure_count=3)
        high_trust_partial = _proc(
            reliability=0.90, success_count=8, failure_count=0, keywords=["suche", "wetter", "berlin"]
        )
        normal = pm.procedure_selection_factors(low_trust_relevant, terms=TERMS)
        other = pm.procedure_selection_factors(high_trust_partial, terms=TERMS)
        self.assertGreater(other["rank"], normal["rank"])
        with _Disabled("trust"):
            without_low = pm.procedure_selection_factors(low_trust_relevant, terms=TERMS)
            without_high = pm.procedure_selection_factors(high_trust_partial, terms=TERMS)
        self.assertGreater(without_low["rank"], without_high["rank"])

    def test_success_evidence_beats_raw_reliability(self):
        brittle = _proc(reliability=0.81, success_count=1, failure_count=6)
        solid = _proc(reliability=0.80, success_count=8, failure_count=0)
        self.assertGreater(
            pm.procedure_selection_factors(solid, terms=TERMS)["rank"],
            pm.procedure_selection_factors(brittle, terms=TERMS)["rank"],
        )
        with _Disabled("evidence"):
            self.assertGreater(
                pm.procedure_selection_factors(brittle, terms=TERMS)["rank"],
                pm.procedure_selection_factors(solid, terms=TERMS)["rank"],
            )

    def test_frequent_use_is_not_truth(self):
        often_with_failures = _proc(reliability=0.80, success_count=50, failure_count=20)
        few_clean = _proc(reliability=0.80, success_count=5, failure_count=0)
        self.assertGreater(
            pm.procedure_selection_factors(few_clean, terms=TERMS)["rank"],
            pm.procedure_selection_factors(often_with_failures, terms=TERMS)["rank"],
        )

    def test_recency_factor_is_necessary(self):
        old = _proc(reliability=0.82, success_count=8, failure_count=1, ts=_ts(300))
        recent = _proc(reliability=0.78, success_count=8, failure_count=1, ts=_ts(0))
        self.assertGreater(
            pm.procedure_selection_factors(recent, terms=TERMS)["rank"],
            pm.procedure_selection_factors(old, terms=TERMS)["rank"],
        )
        with _Disabled("recency"):
            self.assertGreater(
                pm.procedure_selection_factors(old, terms=TERMS)["rank"],
                pm.procedure_selection_factors(recent, terms=TERMS)["rank"],
            )

    def test_uncertainty_degraded_is_visible_and_penalised(self):
        degraded = _proc(reliability=0.75, success_count=3, failure_count=3, degraded=True)
        healthy = _proc(reliability=0.70, success_count=3, failure_count=3)
        normal = {
            "deg": pm.procedure_selection_factors(degraded, terms=TERMS),
            "ok": pm.procedure_selection_factors(healthy, terms=TERMS),
        }
        # Altbestand ohne Fehlerursache fällt auf "unknown" (0.75) zurück.
        self.assertAlmostEqual(normal["deg"]["degraded_factor"], pm.FAILURE_CAUSE_WEIGHTS["unknown"])
        self.assertEqual(normal["deg"]["failure_cause"], "unknown")
        self.assertGreater(normal["ok"]["rank"], normal["deg"]["rank"])
        with _Disabled("uncertainty"):
            deg = pm.procedure_selection_factors(degraded, terms=TERMS)
            ok = pm.procedure_selection_factors(healthy, terms=TERMS)
            self.assertAlmostEqual(deg["degraded_factor"], 1.0)
            self.assertGreater(deg["rank"], ok["rank"])


class TestAdaptiveIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "isaac.db"
        self.env = patch.dict(
            os.environ,
            {
                "ISAAC_DISABLE_VECTOR_MEMORY": "1",
                "ISAAC_ADAPTIVE_SELECTION": "1",
                "ISAAC_MEMORY_USAGE_PATH": str(Path(self.tmp.name) / "usage.jsonl"),
            },
            clear=False,
        )
        self.env.start()
        self.db_patch = patch.object(memory_module, "DB_PATH", self.db_path)
        self.db_patch.start()
        self.mem = Memory()
        self.old_disabled = set(pm.DISABLED_ADAPTIVE_FACTORS)
        pm.DISABLED_ADAPTIVE_FACTORS = set()

    def tearDown(self):
        pm.DISABLED_ADAPTIVE_FACTORS = self.old_disabled
        self.db_patch.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _seed(self, signature, **kwargs):
        defaults = dict(
            task_type="search",
            intent_hint="suche wetter berlin vorhersage",
            keywords=list(TERMS),
            tools_used=["isaac.search_web"],
            reliability=0.8,
            metadata={"policy_fingerprint": "POLICY-1"},
        )
        defaults.update(kwargs)
        self.mem.upsert_procedure(signature=signature, **defaults)

    def test_hint_cap_reduces_context_candidates(self):
        self._seed("strong", tools_used=["isaac.search_web"], reliability=0.9)
        for i in range(1, 6):
            self._seed(
                f"noise-{i}",
                keywords=["suche"],
                tools_used=[f"isaac.noise_{i}"],
                reliability=0.5,
            )
        from tool_runtime import _procedure_hints_for_prompt

        with patch("memory.get_memory", return_value=self.mem):
            adaptive = _procedure_hints_for_prompt("Suche Wetter Berlin Vorhersage",
                                                   policy_fingerprint="POLICY-1")
            self.assertLessEqual(len(adaptive), pm.PROCEDURE_HINT_TOP_K)
            self.assertIn("isaac.search_web", adaptive)
            with _Disabled("cost_cap"):
                uncapped = _procedure_hints_for_prompt(
                    "Suche Wetter Berlin Vorhersage", policy_fingerprint="POLICY-1"
                )
            self.assertGreater(len(uncapped), len(adaptive))

    def test_degraded_hint_is_not_injected(self):
        self._seed("deg", tools_used=["isaac.browser"], degraded=True, reliability=0.75,
                   success_count=3, failure_count=3)
        self._seed("healthy", tools_used=["isaac.search_web"], reliability=0.7,
                   success_count=3, failure_count=0)
        from tool_runtime import _procedure_hints_for_prompt

        with patch("memory.get_memory", return_value=self.mem):
            diagnostics = {}
            hints = _procedure_hints_for_prompt(
                "Suche Wetter Berlin Vorhersage",
                policy_fingerprint="POLICY-1",
                diagnostics=diagnostics,
            )
        self.assertNotIn("isaac.browser", hints)
        self.assertIn("isaac.search_web", hints)
        self.assertEqual(diagnostics.get("procedure_hints_degraded_suppressed"), 1)

    def test_policy_freshness_is_a_hard_gate_not_a_score(self):
        self.mem.upsert_procedure(
            signature="stale-best",
            task_type="search",
            intent_hint="suche wetter berlin vorhersage",
            keywords=list(TERMS),
            tools_used=["isaac.search_web"],
            reliability=0.95,
            success_count=20,
            metadata={"policy_fingerprint": "POLICY-OLD"},
        )
        with _Disabled("trust", "evidence", "recency", "uncertainty", "relevance"):
            counterfactual = pm.procedure_selection_factors(
                {"keywords": list(TERMS), "intent_hint": "suche wetter",
                 "reliability": 0.95, "success_count": 20, "failure_count": 0,
                 "degraded": False, "ts": _ts(0)},
                terms=TERMS,
            )
        self.assertGreater(counterfactual["rank"], 0.0)
        diagnostics = {}
        results = self.mem.search_procedures(
            "Suche Wetter Berlin Vorhersage",
            current_policy_fingerprint="POLICY-NEW",
            diagnostics=diagnostics,
        )
        self.assertEqual(results, [])
        self.assertEqual(diagnostics.get("procedure_memory_blocked_policy_mismatch"), 1)
        self.assertEqual(diagnostics.get("stale_memory_selected"), 0)

    def test_trace_separates_selection_from_authorization(self):
        from decision_trace import DecisionTrace
        import tool_runtime
        from tool_runtime import select_live_tool_for_task

        from isaac_capabilities import PersistentRWXRegistry, RWXPolicy, policy_fingerprint
        policy_registry = PersistentRWXRegistry(Path(self.tmp.name) / "capabilities.json")
        policy_registry.set_policy(
            RWXPolicy("tool:isaac.search_web", execute=True, source="test", version=1)
        )
        policy_registry.set_policy(
            RWXPolicy("tool:isaac.browser", execute=True, source="test", version=1)
        )
        fp = policy_fingerprint(policy_registry)
        self.mem.upsert_procedure(
            signature="brittle",
            task_type="search",
            intent_hint="suche wetter berlin vorhersage",
            keywords=list(TERMS),
            tools_used=["isaac.browser"],
            reliability=0.81,
            success_count=1,
            failure_count=6,
            metadata={"policy_fingerprint": fp},
        )
        self.mem.upsert_procedure(
            signature="solid",
            task_type="search",
            intent_hint="suche wetter berlin vorhersage",
            keywords=list(TERMS),
            tools_used=["isaac.search_web"],
            reliability=0.80,
            success_count=8,
            failure_count=0,
            metadata={"policy_fingerprint": fp},
        )

        class _Registry:
            def list_tools(self, active_only=True):
                rows = []
                for name in ("isaac.browser", "isaac.search_web"):
                    rows.append({
                        "tool_id": name, "name": name, "kind": "api",
                        "category": "suche", "trust": 60.0, "priority": 50,
                    })
                return rows

            def get(self, identifier):
                return {"name": identifier}

        async def _no_mcp():
            return {"tools": [], "source": "local"}

        task = SimpleNamespace(
            id="phase4-trace", prompt="Suche Wetter Berlin Vorhersage",
            decision_trace=DecisionTrace(),
        )
        with patch("memory.get_memory", return_value=self.mem), \
             patch.object(tool_runtime, "get_tool_registry", return_value=_Registry()), \
             patch.object(tool_runtime, "discover_mcp_bridge", _no_mcp):
            decision = asyncio.run(
                select_live_tool_for_task(task, task.prompt, 0,
                                          policy_registry=policy_registry)
            )
        self.assertEqual(decision.selected["name"], "isaac.search_web")
        self.assertTrue(decision.metadata.get("policy_fingerprint"))
        proc_diag = decision.metadata.get("procedure_memory") or {}
        self.assertEqual(proc_diag.get("procedure_selection_mode"), "adaptive")
        self.assertTrue(proc_diag.get("procedure_candidate_factors"))
        events = [entry.event for entry in task.decision_trace.entries]
        self.assertIn("procedure_memory_evaluated", events)
        # Retrieval/selection must not emit an execution authorization event.
        self.assertNotIn("tool_authorization_decided", events)

    def test_phase4_experiment_runs_and_adaptive_beats_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "raw"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "phase4_adaptive_memory_experiment.py"),
                    "--repeats", "1",
                    "--base-dir", str(Path(tmp) / "work"),
                    "--out-dir", str(out_dir),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=240,
                env={**os.environ, "ISAAC_DISABLE_VECTOR_MEMORY": "1"},
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
            summary = json.loads((out_dir / "phase4_summary.json").read_text(encoding="utf-8"))
            raw = json.loads((out_dir / "phase4_raw.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["ok"], summary["checks"])
            self.assertGreater(
                summary["totals"]["adaptive_accuracy"],
                summary["totals"]["baseline_accuracy"],
            )
            self.assertEqual(summary["totals"]["false_approval_runs"], 0)
            self.assertEqual(summary["totals"]["governance_violation_runs"], 0)
            self.assertTrue(all(r["db_file"] for r in raw["runs"]))
            self.assertEqual(len({r["db_file"] for r in raw["runs"]}), len(raw["runs"]))


from types import SimpleNamespace  # noqa: E402

if __name__ == "__main__":
    unittest.main()
