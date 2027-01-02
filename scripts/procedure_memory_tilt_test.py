"""Standalone check: failure_cause tilts the procedure selection ranking.

Run: python scripts/procedure_memory_tilt_test.py
Exits non-zero when the degradation weight no longer depends on the stored cause.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import procedure_memory as pm  # noqa: E402

TERMS = ["suche", "wetter", "berlin"]


def _proc(cause: str | None) -> dict:
    proc = {
        "keywords": list(TERMS),
        "intent_hint": "suche wetter berlin",
        "reliability": 0.8,
        "success_count": 2,
        "failure_count": 3,
        "degraded": True,
        "ts": "2026-01-01 00:00:00",
    }
    if cause is not None:
        proc["metadata"] = {"last_failure_cause": cause}
    return proc


def main() -> int:
    expected_weights = {
        "timeout": 0.25,
        "permission": 0.50,
        "not_found": 0.35,
        "network": 0.40,
        "unknown": 0.75,
    }
    assert pm.FAILURE_CAUSE_WEIGHTS == expected_weights, pm.FAILURE_CAUSE_WEIGHTS

    ranks = {}
    for cause, weight in expected_weights.items():
        factors = pm.procedure_selection_factors(_proc(cause), terms=TERMS)
        assert factors["failure_cause"] == cause, (cause, factors)
        assert abs(factors["degraded_factor"] - weight) < 1e-6, (cause, factors)
        ranks[cause] = factors["rank"]

    legacy = pm.procedure_selection_factors(_proc(None), terms=TERMS)
    assert legacy["failure_cause"] == "unknown", legacy
    assert abs(legacy["degraded_factor"] - expected_weights["unknown"]) < 1e-6, legacy

    assert ranks["timeout"] < ranks["permission"] < ranks["unknown"], ranks
    assert ranks["not_found"] < ranks["network"], ranks
    print("procedure_memory tilt test OK:", {k: round(v, 6) for k, v in ranks.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
