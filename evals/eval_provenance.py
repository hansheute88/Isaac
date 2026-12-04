from __future__ import annotations

"""G1 – Eval Provenance Envelope (`isaac.eval.provenance.v1`).

Test-/eval-seitig: bindet ein Runner-Ergebnis an Source-Revision, Harness-,
Task-Suite- und Ergebnis-Hash, Umgebung, Seed und Determinismus. Liefert
Integrität, keine Authentizität und keine Signatur; kein Netzwerk, kein
Schreiben, keine Laufzeitautorität.
"""

import hashlib
import os
import platform
import subprocess
from pathlib import Path
from typing import Any, Iterable, Mapping

from governance_integrity import sha256_json

SCHEMA = "isaac.eval.provenance.v1"
EVALS_DIR = Path(__file__).resolve().parent
TASK_SUITE_FILES = ("tasks_100_e2e.json",)
DEPENDENCY_FILES = (
    "requirements.txt",
    "requirements-free.txt",
    "requirements-memory-extra.txt",
)
REQUIRED_FIELDS = (
    "source_revision",
    "harness_hash",
    "task_suite_hash",
    "dependency_lock_hash",
    "environment",
    "seed",
    "deterministic",
    "result_hash",
    "manifest_hash",
)
# Laufzeitwerte sind bei jedem Lauf anders. Sie bleiben im Messartefakt, dürfen
# aber nicht in `result_hash` eingehen, sonst ist derselbe Lauf nie reproduzierbar.
# `commit_hash` gehört dazu: LearningEngine.commit_candidate() hasht candidate_id
# (uuid4) und ts (time.time()), trägt also keinen Messinhalt.
RUNTIME_KEYS = frozenset(
    {"timestamp", "duration", "total_runtime_seconds", "commit_hash"}
)


def stable_result(value: Any) -> Any:
    """Kopie eines Runner-Ergebnisses ohne laufzeitabhängige Felder."""
    if isinstance(value, Mapping):
        return {
            key: stable_result(item)
            for key, item in value.items()
            if key not in RUNTIME_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [stable_result(item) for item in value]
    return value


def _file_digest(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    found = False
    for path in sorted(paths, key=lambda item: item.name):
        if not path.is_file():
            continue
        found = True
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest() if found else "none"


def source_revision() -> str:
    env_revision = os.getenv("GITHUB_SHA", "").strip()
    if env_revision:
        return env_revision
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(EVALS_DIR.parent),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    revision = completed.stdout.strip()
    return revision if completed.returncode == 0 and revision else "unknown"


def harness_hash() -> str:
    return _file_digest(EVALS_DIR.glob("*.py"))


def task_suite_hash() -> str:
    return _file_digest(EVALS_DIR / name for name in TASK_SUITE_FILES)


def dependency_lock_hash() -> str:
    return _file_digest(EVALS_DIR.parent / name for name in DEPENDENCY_FILES)


def _env_flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def eval_seed() -> int:
    raw = os.getenv("ISAAC_EVAL_SEED", "0").strip()
    try:
        return int(raw)
    except ValueError:
        return 0


def deterministic_eval() -> bool:
    return _env_flag("ISAAC_EVAL_DETERMINISTIC", "1")


def environment() -> dict:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "flags": {
            "vector_memory": "disabled" if _env_flag("ISAAC_DISABLE_VECTOR_MEMORY") else "enabled",
            "deterministic": deterministic_eval(),
        },
    }


def suite_provenance(result: Mapping[str, Any]) -> list[dict]:
    suites: list[dict] = []
    for index, suite in enumerate(result.get("suites") or []):
        if not isinstance(suite, Mapping):
            continue
        model_ids = suite.get("model_ids")
        if isinstance(model_ids, str):
            model_ids = [model_ids]
        elif not isinstance(model_ids, list):
            model_ids = []
        suites.append(
            {
                "suite": str(suite.get("suite") or suite.get("name") or f"suite_{index}"),
                "passed": int(suite.get("passed") or 0),
                "total": int(suite.get("total") or 0),
                "model_ids": [str(item) for item in model_ids],
                "synthetic": bool(suite.get("synthetic", False)),
            }
        )
    return suites


def build_provenance(
    result: Mapping[str, Any],
    *,
    seed: int | None = None,
    deterministic: bool | None = None,
) -> dict:
    """Baut das G1-Manifest um ein Runner-Ergebnis und versiegelt es mit SHA-256.

    Erwartet ein Ergebnis, das keine Laufzeitwerte mehr enthält (`stable_result`);
    sonst unterscheidet sich `result_hash` bei jedem Lauf.
    """
    manifest = {
        "schema": SCHEMA,
        "source_revision": source_revision(),
        "harness_hash": harness_hash(),
        "task_suite_hash": task_suite_hash(),
        "dependency_lock_hash": dependency_lock_hash(),
        "environment": environment(),
        "seed": eval_seed() if seed is None else int(seed),
        "deterministic": deterministic_eval() if deterministic is None else bool(deterministic),
        "result_hash": sha256_json(dict(result)),
        "suites": suite_provenance(result),
    }
    manifest["manifest_hash"] = sha256_json(manifest)
    return manifest


def verify_provenance(manifest: Mapping[str, Any]) -> dict:
    """Prüft Pflichtfelder und die Selbstversiegelung; `ok` nur ohne Befund."""
    if not isinstance(manifest, Mapping):
        return {"ok": False, "problems": ["manifest_not_an_object"]}
    problems: list[str] = []
    if manifest.get("schema") != SCHEMA:
        problems.append("schema")
    for field in REQUIRED_FIELDS:
        value = manifest.get(field)
        if value is None or value == "" or value == [] or value == {}:
            problems.append(f"missing_{field}")
    expected = manifest.get("manifest_hash")
    if expected:
        body = {key: value for key, value in manifest.items() if key != "manifest_hash"}
        if sha256_json(body) != expected:
            problems.append("manifest_hash_mismatch")
    return {"ok": not problems, "problems": problems}
