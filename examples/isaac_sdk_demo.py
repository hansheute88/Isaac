"""Offline demo of the Isaac 2.0 SDK facade.

No providers, no tools, no network. Prints a machine-readable summary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running the example directly from a checkout: python3 examples/isaac_sdk_demo.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from isaac_capabilities import Capability
from isaac_causal import CausalEvent, CausalNodeType
from isaac_sdk import AgentRuntime


def main() -> int:
    runtime = AgentRuntime(audit=True, causal_memory=True, watchdog=True)
    runtime.policy.allow(
        resource="filesystem:/workspace",
        read=True,
        write=True,
        execute=False,
    )

    write = runtime.policy.check(
        resource="filesystem:/workspace",
        capability=Capability.WRITE,
        task_id="demo-1",
        reason="demo write inside workspace",
    )
    execute = runtime.policy.check(
        resource="filesystem:/workspace",
        capability=Capability.EXECUTE,
        task_id="demo-1",
        reason="demo execute must stay blocked",
    )

    events = [
        CausalEvent(
            event_id="policy-1",
            task_id="demo-1",
            node_type=CausalNodeType.POLICY_DECISION,
            timestamp_ms=1,
            source="decision_trace",
            event="capability_decision",
            data={"allowed": write.allowed},
            sequence=1,
        ),
        CausalEvent(
            event_id="error-1",
            task_id="demo-1",
            node_type=CausalNodeType.ERROR,
            timestamp_ms=2,
            source="decision_trace",
            event="execution_failed",
            data={"caused_by_event_id": "policy-1"},
            sequence=2,
        ),
    ]
    trace = runtime.trace(events, target_event_id="error-1")
    report = runtime.root_cause(events, target_event_id="error-1")

    print(
        json.dumps(
            {
                "schema": "isaac.sdk.demo.v1",
                "sdk_version": runtime.SDK_VERSION,
                "policy": {
                    "write_allowed": write.allowed,
                    "execute_allowed": execute.allowed,
                    "write_audit_event_id": write.audit_event_id,
                    "execute_audit_event_id": execute.audit_event_id,
                },
                "trace": {
                    "schema": trace["schema"],
                    "events": len(trace["events"]),
                    "edges": len(trace["edges"]),
                },
                "root_cause": {
                    "schema": report["schema"],
                    "target_event_id": report["target_event_id"],
                    "candidate_count": report["candidate_count"],
                    "candidates": report["candidates"],
                },
            },
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
