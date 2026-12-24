#!/usr/bin/env python3
"""Before/after measurement for bounded paged scanning in search_procedures().

Before the cap, search_procedures() read the whole task_procedures table with
one unbounded query and fetched all rows at once. After the change, the SQL
query is capped at PROCEDURE_SEARCH_MAX_SCAN_ROWS rows and fetched in pages of
PROCEDURE_SEARCH_PAGE_SIZE rows. Both modes keep the same per-row policy
freshness gate.

The "before" mode reproduces the old query path through a connection proxy:
it runs the old unbounded SELECT and calls fetchall() once. The "after" mode
runs the capped query and paged fetchmany() path. This script uses an isolated
temporary DATA_DIR/database and never touches production state or providers.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

QUERY = "synthetic invoice lookup"
CURRENT_FP = "POLICY-CURRENT"
STALE_FP = "POLICY-OLD"
CANDIDATE_SIGNATURE = "benchmark-current-procedure"
BEFORE_QUERY = "SELECT * FROM task_procedures ORDER BY reliability DESC, ts DESC"


def _seed_rows(memory_module, rows: int) -> None:
    """Insert one current candidate plus stale rows directly, outside timing."""
    now = "2026-12-24 00:00:00"
    keywords = json.dumps(["synthetic", "invoice", "lookup"])
    tools = json.dumps(["web_search"])
    stale_meta = json.dumps({"policy_fingerprint": STALE_FP})
    current_meta = json.dumps({"policy_fingerprint": CURRENT_FP})
    payload = [
        (
            CANDIDATE_SIGNATURE,
            now,
            "search",
            "synthetic invoice lookup",
            keywords,
            tools,
            "",
            1.0,
            0,
            0,
            "",
            0.0,
            "",
            0,
            current_meta,
        )
    ]
    payload.extend(
        (
            f"stale-procedure-{rows}-{index}",
            now,
            "search",
            "synthetic invoice lookup",
            keywords,
            tools,
            "",
            0.99,
            0,
            0,
            "",
            0.0,
            "",
            0,
            stale_meta,
        )
        for index in range(rows - 1)
    )
    with memory_module._conn() as con:
        con.executemany(
            "INSERT INTO task_procedures "
            "(signature, ts, task_type, intent_hint, keywords, tools_used, "
            "trace_summary, reliability, success_count, failure_count, "
            "last_task_id, last_score, last_status, degraded, metadata) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            payload,
        )


class _Capture:
    def __init__(self):
        self.statements: list[str] = []
        self.fetch_requests: list[int] = []
        self.fetch_counts: list[int] = []


class _CursorProxy:
    def __init__(self, cursor, capture: _Capture):
        self._cursor = cursor
        self._capture = capture

    def fetchmany(self, size):
        page = self._cursor.fetchmany(size)
        self._capture.fetch_requests.append(int(size))
        self._capture.fetch_counts.append(len(page))
        return page

    def __getattr__(self, name):
        return getattr(self._cursor, name)


class _PrefetchedCursor:
    """Expose one fetchall() result through the fetchmany() interface."""

    def __init__(self, rows, capture: _Capture):
        self._rows = rows
        self._capture = capture
        self._served = False

    def fetchmany(self, size):
        self._capture.fetch_requests.append(int(size))
        page = [] if self._served else self._rows
        self._served = True
        self._capture.fetch_counts.append(len(page))
        return page

    def close(self):
        pass


class _ConnProxy:
    def __init__(self, con, capture: _Capture, *, before: bool):
        self._con = con
        self._capture = capture
        self._before = before

    def execute(self, sql, parameters=()):
        text = str(sql)
        if self._before and "FROM task_procedures" in text:
            text = BEFORE_QUERY
            parameters = ()
            cursor = self._con.execute(text)
            rows = cursor.fetchall()
            cursor.close()
            self._capture.statements.append(text)
            return _PrefetchedCursor(rows, self._capture)
        self._capture.statements.append(text)
        return _CursorProxy(self._con.execute(sql, parameters), self._capture)

    def __getattr__(self, name):
        return getattr(self._con, name)


@contextlib.contextmanager
def _capture_procedure_conn(memory_module, *, before: bool):
    capture = _Capture()
    real_conn = memory_module._conn

    @contextlib.contextmanager
    def proxied_conn():
        with real_conn() as con:
            yield _ConnProxy(con, capture, before=before)

    with patch.object(memory_module, "_conn", proxied_conn):
        yield capture


def _run_search(memory_module, mem, *, before: bool) -> dict:
    diagnostics: dict[str, int] = {}
    with _capture_procedure_conn(memory_module, before=before) as capture:
        started = time.perf_counter()
        results = mem.search_procedures(
            QUERY,
            limit=3,
            current_policy_fingerprint=CURRENT_FP,
            diagnostics=diagnostics,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000.0

    if [item["signature"] for item in results] != [CANDIDATE_SIGNATURE]:
        raise RuntimeError(
            f"unexpected selected procedures: {[item['signature'] for item in results]}"
        )
    selects = [
        stmt for stmt in capture.statements if "FROM task_procedures" in stmt
    ]
    return {
        "elapsed_ms": elapsed_ms,
        "rows_scanned": int(diagnostics.get("procedure_memory_evaluated", 0)),
        "blocked_policy_mismatch": int(
            diagnostics.get("procedure_memory_blocked_policy_mismatch", 0)
        ),
        "queries": len(selects),
        "pages_fetched": sum(
            1 for count in capture.fetch_counts if count > 0
        ),
    }


def _summarize(samples: list[dict]) -> dict:
    times = [sample["elapsed_ms"] for sample in samples]
    first = samples[0]
    return {
        "median_ms": round(statistics.median(times), 3),
        "min_ms": round(min(times), 3),
        "max_ms": round(max(times), 3),
        "rows_scanned": first["rows_scanned"],
        "queries": first["queries"],
        "pages_fetched": first["pages_fetched"],
        "blocked_policy_mismatch": first["blocked_policy_mismatch"],
    }


def _measure_size(memory_module, mem, rows: int, repeats: int, warmups: int) -> dict:
    page_size = memory_module.PROCEDURE_SEARCH_PAGE_SIZE
    max_scan = memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS
    expected_after_scanned = min(rows, max_scan)
    expected_after_pages = (
        expected_after_scanned + page_size - 1
    ) // page_size
    expected_before = {
        "rows_scanned": rows,
        "queries": 1,
        "pages_fetched": 1,
        "blocked_policy_mismatch": rows - 1,
    }
    expected_after = {
        "rows_scanned": expected_after_scanned,
        "queries": 1,
        "pages_fetched": expected_after_pages,
        "blocked_policy_mismatch": expected_after_scanned - 1,
    }

    def sample(before: bool) -> dict:
        result = _run_search(memory_module, mem, before=before)
        expected = expected_before if before else expected_after
        for key, value in expected.items():
            if result[key] != value:
                raise RuntimeError(
                    f"unexpected {key} for rows={rows} before={before}: "
                    f"expected {value}, got {result[key]}"
                )
        return result

    for _ in range(warmups):
        sample(False)
        sample(True)

    before_samples: list[dict] = []
    after_samples: list[dict] = []
    for _ in range(repeats):
        after_samples.append(sample(False))
        before_samples.append(sample(True))

    before = _summarize(before_samples)
    after = _summarize(after_samples)
    return {
        "rows_in_table": rows,
        "repeats": repeats,
        "before": before,
        "after": after,
        "median_time_ratio": (
            round(before["median_ms"] / after["median_ms"], 2)
            if after["median_ms"] > 0
            else None
        ),
        "scan_reduction_factor": (
            round(before["rows_scanned"] / after["rows_scanned"], 2)
            if after["rows_scanned"] > 0
            else None
        ),
    }


def run_measurement(
    row_counts: tuple[int, ...] = (500, 1000, 5000, 10000, 50000),
    repeats: int = 5,
    warmups: int = 1,
) -> dict:
    with tempfile.TemporaryDirectory(prefix="isaac-procedure-scan-") as tmp:
        state_dir = Path(tmp) / "state"
        os.environ["ISAAC_STATE_DIR"] = str(state_dir)
        os.environ["ISAAC_DATA_DIR"] = str(state_dir / "data")
        os.environ["ISAAC_DISABLE_VECTOR_MEMORY"] = "1"
        os.environ["ISAAC_MEMORY_USAGE_PATH"] = str(Path(tmp) / "usage.jsonl")

        import memory as memory_module

        results = []
        for rows in row_counts:
            db_path = Path(tmp) / f"measure_{rows}.db"
            with patch.object(memory_module, "DB_PATH", db_path):
                mem = memory_module.Memory()
                _seed_rows(memory_module, rows)
                results.append(
                    _measure_size(memory_module, mem, rows, repeats, warmups)
                )
        page_size = memory_module.PROCEDURE_SEARCH_PAGE_SIZE
        max_scan = memory_module.PROCEDURE_SEARCH_MAX_SCAN_ROWS

    return {
        "benchmark": "procedure_search_paging",
        "method": (
            "search_procedures() on isolated seeded task_procedures rows; before "
            "runs the old unbounded SELECT ... fetchall() query path through a "
            "connection proxy, after caps the SQL query and fetches pages of "
            "page_size; both keep the per-row policy freshness gate; "
            "median_time_ratio is before median / after median (>1 means after "
            "is faster)"
        ),
        "page_size": page_size,
        "max_scan_rows": max_scan,
        "repeats": repeats,
        "warmups": warmups,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rows",
        default="500,1000,5000,10000,50000",
        help=(
            "Comma-separated table row counts "
            "(default: 500,1000,5000,10000,50000)"
        ),
    )
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--out", default="", help="Optional JSON output path")
    args = parser.parse_args(argv)
    row_counts = tuple(
        int(part.strip()) for part in args.rows.split(",") if part.strip()
    )
    if not row_counts or any(rows < 1 for rows in row_counts):
        parser.error("--rows must contain positive integers")
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.warmups < 0:
        parser.error("--warmups cannot be negative")

    report = run_measurement(row_counts, args.repeats, args.warmups)
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
