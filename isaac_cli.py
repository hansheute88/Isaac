"""Isaac 2.0 CLI — offline control and inspection (Track G).

Every command works against an explicit state directory (``--state-dir`` or
``ISAAC_STATE_DIR``). The CLI reads persisted audit/capability/quarantine state
and performs only guarded, audited state changes. It never calls a provider or
the network. The default ``run`` returns only the SDK envelope; the explicit
``run --execute`` delegates a local file task to the existing executor.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_APPROVAL = 3
EXIT_POLICY = 4
EXIT_STATE = 5

CLI_SCHEMA_VERSION = 1


def _payload(schema: str, **fields: Any) -> dict[str, Any]:
    """Build the versioned top-level JSON contract for every CLI payload."""
    payload = {"schema": schema, "schema_version": CLI_SCHEMA_VERSION}
    payload.update(fields)
    return payload


def _print_error(message: str, code: int) -> int:
    """Emit the single versioned error shape and return its exit code."""
    print(json.dumps(
        _payload("isaac.cli.error.v1", ok=False, error=message, exit_code=code),
        ensure_ascii=False,
        sort_keys=True,
    ))
    return code


class CliError(Exception):
    def __init__(self, message: str, code: int = EXIT_USAGE):
        super().__init__(message)
        self.code = code


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="isaac",
        description="Isaac 2.0 offline control and inspection CLI.",
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="State directory (defaults to ISAAC_STATE_DIR or the checkout).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize an empty state directory.")

    run = sub.add_parser("run", help="Return the SDK envelope or execute a local file task.")
    run.add_argument("--task", required=True, help="Task text or contract label.")
    run.add_argument("--task-id", default="", help="Task id for the envelope/execution.")
    run.add_argument(
        "--execute",
        action="store_true",
        help="Execute a local file task through the existing Executor (no provider/network).",
    )

    audit = sub.add_parser("audit", help="Read persisted audit records.")
    audit.add_argument("--limit", type=int, default=5000)
    audit.add_argument("--task-id", default="")
    audit.add_argument("--verify", action="store_true", help="Verify audit hash chain and seal.")

    trace = sub.add_parser("trace", help="Build a causal trace for one task id.")
    trace.add_argument("task_id")
    trace.add_argument("--limit", type=int, default=5000)

    root = sub.add_parser("root-cause", help="Rank root-cause candidates for a task id.")
    root.add_argument("task_id")
    root.add_argument("--limit", type=int, default=5000)

    caps = sub.add_parser("capabilities", help="Inspect or change persisted R/W/X policies.")
    caps.add_argument("--resource", default="")
    caps.add_argument("--allow", action="store_true")
    caps.add_argument("--deny", action="store_true")
    caps.add_argument("--read", action="store_true")
    caps.add_argument("--write", action="store_true")
    caps.add_argument("--execute", action="store_true")
    caps.add_argument("--check", action="store_true")
    caps.add_argument("--capability", choices=["read", "write", "execute"], default="")
    caps.add_argument("--task-id", default="")
    caps.add_argument("--source", default="cli")
    caps.add_argument("--approve", action="store_true")
    caps.add_argument("--verify", action="store_true", help="Verify registry integrity.")
    caps.add_argument("--limit", type=int, default=5000)

    quarantine = sub.add_parser("quarantine", help="Persist or release a guarded provider quarantine.")
    quarantine.add_argument("provider")
    quarantine.add_argument("--release", action="store_true")
    quarantine.add_argument("--approve", action="store_true")
    quarantine.add_argument("--reason", default="")
    quarantine.add_argument("--task-id", default="")
    quarantine.add_argument("--verify", action="store_true", help="Verify ledger integrity.")

    benchmark = sub.add_parser("benchmark", help="Run the offline 2.0 benchmarks.")
    benchmark.add_argument("--suite", choices=["e1", "e2", "e3", "all"], default="e1")

    report = sub.add_parser("report", help="Build and verify the F1 governance evidence package.")
    report.add_argument("--out", default="")
    report.add_argument("--limit", type=int, default=5000)

    return parser


def _resolve_state_root(raw: str) -> Path:
    if raw.strip():
        return Path(raw).expanduser().resolve()
    env = os.environ.get("ISAAC_STATE_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parent


def _paths(root: Path) -> dict[str, Path]:
    data = root / "data"
    return {
        "data": data,
        "audit": data / "audit.jsonl",
        "registry": data / "capabilities.json",
        "quarantine": data / "quarantine.json",
    }


def _read_audit(limit: int, task_id: str = "") -> list[dict[str, Any]]:
    from audit import AuditLog

    records = AuditLog.read_from_disk(limit)
    if task_id:
        records = [record for record in records if str(record.get("task_id") or "") == task_id]
    return records


def _cmd_init(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from isaac_capabilities import PersistentRWXRegistry
    from isaac_guardrails import QuarantineLedger

    paths = _paths(root)
    paths["data"].mkdir(parents=True, exist_ok=True)
    registry = PersistentRWXRegistry(paths["registry"])
    registry.save()
    ledger = QuarantineLedger(paths["quarantine"])
    ledger.save()
    return _payload(
        "isaac.cli.init.v1",
        ok=True,
        state_dir=str(root),
        data_dir=str(paths["data"]),
        registry=str(paths["registry"]),
        quarantine=str(paths["quarantine"]),
        policy_count=len(registry.policies()),
    )


def _load_local_file_runtime():
    """Load the executor only for the opt-in local FILE path.

    The minimal wheel deliberately does not ship the executor or its runtime
    dependencies. Keep that import lazy so the installed envelope path works,
    and turn a missing runtime into a stable CLI rejection instead of a
    traceback.
    """
    try:
        from executor import Executor, TaskType
    except ModuleNotFoundError as exc:
        # Only a genuinely absent top-level runtime module is the installed-
        # wheel case. Import failures inside executor.py must stay visible as
        # checkout errors instead of being rewritten into this rejection.
        if exc.name != "executor":
            raise
        raise CliError(
            "run --execute requires the full Isaac runtime; the installed CLI "
            f"is missing module {exc.name!r}. The minimal wheel supports only "
            "the SDK-envelope path.",
            EXIT_USAGE,
        ) from None
    from file_access import parse_file_command
    return Executor, TaskType, parse_file_command


def _cmd_run(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    if args.execute:
        import asyncio

        Executor, TaskType, parse_file_command = _load_local_file_runtime()
        if not parse_file_command(args.task):
            raise CliError(
                "--execute supports local file tasks only; the provider-backed "
                "execution path remains with the live runtime",
                EXIT_USAGE,
            )

        executor = Executor()
        task = executor.create_task(
            typ=TaskType.FILE,
            prompt=args.task,
            beschreibung="isaac run --execute",
            task_id=args.task_id or None,
        )
        asyncio.run(executor._execute(task))
        status = task.status.value
        return _payload(
            "isaac.cli.run.v1",
            ok=status == "done",
            task_id=task.id,
            executed=True,
            output={"status": status, "answer": task.antwort, "error": task.fehler},
            note="Executed locally through the existing Executor; no provider or network.",
        )

    from isaac_sdk import AgentRuntime

    task = {"task": args.task, "task_id": args.task_id}
    result = AgentRuntime().run(task, task_id=args.task_id)
    return _payload(
        "isaac.cli.run.v1",
        ok=result.ok,
        task_id=result.task_id,
        executed=False,
        output=result.output,
        note="SDK envelope only; execution remains with the existing runtime.",
    )


def _cmd_audit(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    if args.verify:
        from audit import verify_audit_file

        audit_path = _paths(root)["audit"]
        integrity = verify_audit_file(audit_path)
        return _payload(
            "isaac.cli.integrity.v1",
            ok=bool(integrity.get("valid")),
            artifact="audit_log",
            path=str(audit_path),
            provider="",
            integrity=integrity,
        )

    records = _read_audit(args.limit, args.task_id)
    return _payload(
        "isaac.cli.audit.v1",
        ok=True,
        state_dir=str(root),
        task_id=args.task_id,
        count=len(records),
        records=records,
    )


def _task_events(task_id: str, limit: int):
    from isaac_causal import normalize_audit_events

    return normalize_audit_events(_read_audit(limit, task_id))


def _cmd_trace(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from isaac_sdk import AgentRuntime

    events = _task_events(args.task_id, args.limit)
    trace = AgentRuntime().trace(events)
    return _payload(
        "isaac.cli.trace.v1",
        ok=True,
        task_id=args.task_id,
        found=bool(events),
        event_count=len(events),
        trace=trace,
    )


def _cmd_root_cause(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from isaac_sdk import AgentRuntime

    events = _task_events(args.task_id, args.limit)
    if not events:
        raise CliError(f"no audit events for task_id={args.task_id!r}", EXIT_USAGE)
    target = next(
        (event for event in reversed(events) if event.node_type.value == "Error"),
        events[-1],
    )
    report = AgentRuntime().root_cause(events, target_event_id=target.event_id)
    return _payload(
        "isaac.cli.root_cause.v1",
        ok=True,
        task_id=args.task_id,
        target_event_id=target.event_id,
        report=report,
    )


def _cmd_capabilities(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from isaac_capabilities import (
        Capability,
        CapabilityRequest,
        PersistentRWXRegistry,
        RWXPolicy,
        evaluate_with_audit,
    )
    from audit import AuditLog

    registry = PersistentRWXRegistry(_paths(root)["registry"])
    integrity = registry.integrity_report()

    if args.verify:
        return _payload(
            "isaac.cli.integrity.v1",
            ok=bool(integrity["valid"]),
            artifact="rwx_registry",
            path=str(registry.path),
            provider="",
            integrity=integrity,
        )

    if args.check:
        if not integrity["valid"]:
            raise CliError(
                f"registry integrity check failed: {integrity.get('reason', 'invalid')}",
                EXIT_STATE,
            )
        if not args.resource or not args.capability:
            raise CliError("--check requires --resource and --capability", EXIT_USAGE)
        decision = evaluate_with_audit(
            registry,
            CapabilityRequest(
                resource=args.resource,
                capability=Capability(args.capability),
                principal="owner",
                reason="cli capability check",
                task_id=args.task_id,
            ),
        )
        return _payload(
            "isaac.cli.capability_check.v1",
            ok=True,
            registry=str(registry.path),
            decision=decision.as_dict(),
        )

    if args.allow or args.deny:
        if not integrity["valid"]:
            raise CliError(
                f"registry integrity check failed: {integrity.get('reason', 'invalid')}",
                EXIT_STATE,
            )
        if not args.approve:
            raise CliError("policy changes require --approve", EXIT_APPROVAL)
        if not args.resource:
            raise CliError("--allow/--deny requires --resource", EXIT_USAGE)
        if args.allow and args.deny:
            raise CliError("--allow and --deny are mutually exclusive", EXIT_USAGE)
        current = registry.get_policy(args.resource)
        policy = RWXPolicy(
            resource=args.resource,
            read=bool(args.read) if args.allow else False,
            write=bool(args.write) if args.allow else False,
            execute=bool(args.execute) if args.allow else False,
            source=args.source,
            version=current.version + 1,
        )
        registry.set_policy(policy)
        entry = AuditLog.action(
            "CLI",
            "capability_policy_set",
            f"resource={policy.resource} read={policy.read} write={policy.write} execute={policy.execute}",
            erfolg=True,
            task_id=args.task_id,
            data=policy.as_dict(),
        )
        return _payload(
            "isaac.cli.capabilities.v1",
            ok=True,
            registry=str(registry.path),
            policy=policy.as_dict(),
            audit_event_id=str(entry.get("event_id") or ""),
        )

    decisions = [
        record for record in _read_audit(args.limit, args.task_id)
        if record.get("typ") == "capability"
    ]
    return _payload(
        "isaac.cli.capabilities.v1",
        ok=True,
        registry=str(registry.path),
        policies=[policy.as_dict() for policy in registry.policies()],
        decisions=decisions,
    )


def _cmd_quarantine(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from isaac_capabilities import (
        Capability,
        CapabilityRequest,
        PersistentRWXRegistry,
        evaluate_with_audit,
    )
    from isaac_guardrails import QuarantineLedger

    provider = (args.provider or "").strip()
    if not provider:
        raise CliError("provider must not be empty", EXIT_USAGE)

    if args.verify:
        ledger = QuarantineLedger(_paths(root)["quarantine"])
        integrity = ledger.integrity_report()
        return _payload(
            "isaac.cli.integrity.v1",
            ok=bool(integrity["valid"]),
            artifact="quarantine_ledger",
            path=str(ledger.path),
            provider=provider,
            integrity=integrity,
        )

    if not args.approve:
        raise CliError("quarantine changes require --approve", EXIT_APPROVAL)

    registry = PersistentRWXRegistry(_paths(root)["registry"])
    registry_integrity = registry.integrity_report()
    if not registry_integrity["valid"]:
        raise CliError(
            f"registry integrity check failed: {registry_integrity.get('reason', 'invalid')}",
            EXIT_STATE,
        )

    ledger = QuarantineLedger(_paths(root)["quarantine"])
    ledger_integrity = ledger.integrity_report()
    if not ledger_integrity["valid"]:
        raise CliError(
            f"quarantine ledger integrity check failed: {ledger_integrity.get('reason', 'invalid')}",
            EXIT_STATE,
        )

    decision = evaluate_with_audit(
        registry,
        CapabilityRequest(
            resource=f"provider:{provider}",
            capability=Capability.WRITE,
            principal="owner",
            reason="cli quarantine release" if args.release else "cli quarantine",
            task_id=args.task_id,
        ),
    )
    if not decision.allowed:
        raise CliError(
            f"policy denies write on provider:{provider}; allow it with "
            f"`isaac capabilities --allow --resource provider:{provider} --write --approve`",
            EXIT_POLICY,
        )

    if args.release:
        record = ledger.release(
            provider, reason=args.reason, approved_by="owner-cli", task_id=args.task_id
        )
    else:
        record = ledger.quarantine(
            provider, reason=args.reason, approved_by="owner-cli", task_id=args.task_id
        )
    return _payload(
        "isaac.cli.quarantine.v1",
        ok=True,
        provider=provider,
        state=record.state,
        record=record.as_dict(),
        status=ledger.status(provider),
        policy_audit_event_id=decision.audit_event_id,
    )


def _cmd_benchmark(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from benchmarks.isaac20_ablation import run_e3_benchmark
    from benchmarks.isaac20_fault_injection import run_e1_benchmark
    from benchmarks.isaac20_metrics import run_e2_metrics

    reports: dict[str, Any] = {}
    if args.suite in {"e1", "all"}:
        reports["e1"] = run_e1_benchmark()
    if args.suite in {"e2", "all"}:
        reports["e2"] = run_e2_metrics()
    if args.suite in {"e3", "all"}:
        reports["e3"] = run_e3_benchmark()

    ok = True
    if "e1" in reports:
        ok = ok and bool(reports["e1"].get("passed"))
    if "e2" in reports:
        ok = ok and bool((reports["e2"].get("raw_measurements") or {}).get("all_runs_passed"))
    if "e3" in reports:
        ok = ok and bool(reports["e3"].get("passed"))

    return _payload(
        "isaac.cli.benchmark.v1",
        ok=ok,
        suite=args.suite,
        reports=reports,
    )


def _cmd_report(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    from benchmarks.isaac20_ablation import run_e3_benchmark
    from benchmarks.isaac20_fault_injection import run_e1_benchmark
    from benchmarks.isaac20_governance import (
        build_governance_evidence,
        verify_governance_evidence,
    )
    from benchmarks.isaac20_metrics import run_e2_metrics

    capability_records = [
        record for record in _read_audit(args.limit) if record.get("typ") == "capability"
    ]
    package = build_governance_evidence(
        e1_report=run_e1_benchmark(),
        e2_report=run_e2_metrics(),
        e3_report=run_e3_benchmark(),
        audit_events=capability_records,
        capability_decisions=capability_records,
    )
    verified = verify_governance_evidence(package)
    result = _payload(
        "isaac.cli.report.v1",
        ok=verified,
        verified=verified,
        state_dir=str(root),
        capability_records=len(capability_records),
        package=package,
    )
    if args.out:
        out = Path(args.out).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(package, indent=2, sort_keys=True), encoding="utf-8")
        result["out"] = str(out)
    return result


_HANDLERS = {
    "init": _cmd_init,
    "run": _cmd_run,
    "audit": _cmd_audit,
    "trace": _cmd_trace,
    "root-cause": _cmd_root_cause,
    "capabilities": _cmd_capabilities,
    "quarantine": _cmd_quarantine,
    "benchmark": _cmd_benchmark,
    "report": _cmd_report,
}


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    root = _resolve_state_root(args.state_dir)
    # Must be set before any config-dependent module is imported.
    os.environ["ISAAC_STATE_DIR"] = str(root)

    try:
        payload = _HANDLERS[args.command](args, root)
    except CliError as exc:
        return _print_error(str(exc), exc.code)
    except Exception as exc:  # fail closed, never claim success
        return _print_error(f"{type(exc).__name__}: {exc}", EXIT_STATE)

    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str))
    if payload.get("schema") == "isaac.cli.integrity.v1" and payload.get("ok") is False:
        return EXIT_STATE
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
