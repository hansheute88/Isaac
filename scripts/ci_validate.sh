#!/usr/bin/env bash
# Gemeinsame Validierung für lokal und CI.
# Einzige Quelle für die Schritte aus .github/workflows/python-package.yml (Job validate):
#   1. py_compile der Kernmodule
#   2. sanity_check.py
#   3. flake8 (nur kritische Fehler E9,F63,F7,F82)
#   4. unittest der CI-Testmodule
#   5. Visual-Watchdog-Tests (scripts/isaac_watch)
#   6. Research-Watch-Schreibpfad (bash -n + verify_research_watch.sh, nur Scratch-Repos)
#   7. eval_runner, nur mit ISAAC_CI_RUN_EVAL=1 (CI: nur auf Python 3.11)
#
#   bash scripts/ci_validate.sh
#   ISAAC_PYTHON=.venv/bin/python bash scripts/ci_validate.sh
#   ISAAC_CI_RUN_EVAL=1 ISAAC_PYTHON=.venv/bin/python bash scripts/ci_validate.sh
#
# Lokal nötig: Abhängigkeiten aus requirements.txt (bzw. requirements-free.txt +
# requirements-validation.txt) und flake8. Fehlt flake8, bricht das Skript ab,
# statt den Lint-Schritt still zu überspringen.
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

PYTHON="${ISAAC_PYTHON:-python3}"
export ISAAC_DISABLE_VECTOR_MEMORY="${ISAAC_DISABLE_VECTOR_MEMORY:-1}"

say() { printf '[ci_validate] %s\n' "$*"; }

if [ ! -f sanity_check.py ]; then
  say "FEHLER: sanity_check.py fehlt (Arbeitsverzeichnis $ROOT?)"
  exit 1
fi

if ! command -v "$PYTHON" >/dev/null 2>&1 && [ ! -x "$PYTHON" ]; then
  say "FEHLER: Python nicht gefunden: $PYTHON (ISAAC_PYTHON setzen)"
  exit 1
fi

say "Python: $("$PYTHON" --version 2>&1) ($PYTHON)"

say "1/6 py_compile Kernmodule"
"$PYTHON" -m py_compile \
  isaac_core.py executor.py low_complexity.py memory.py \
  relay.py logic.py watchdog.py task_checkpoint.py \
  isaac_runtime_audit.py motivation.py file_access.py owner_action.py browser.py \
  isaac_mcp.py tool_runtime.py goal_store.py goal_inquiry.py learning_engine.py \
  task_tool_state.py isaac_sentry.py firecrawl_client.py scripts/firecrawl_research.py

say "2/6 sanity_check.py"
"$PYTHON" sanity_check.py

say "3/6 flake8"
if ! "$PYTHON" -m flake8 --version >/dev/null 2>&1; then
  say "FEHLER: flake8 fehlt für $PYTHON (pip install flake8)"
  exit 1
fi
"$PYTHON" -m flake8 . --extend-exclude=.venv --count --select=E9,F63,F7,F82 --show-source --statistics

say "4/6 unittest"
"$PYTHON" -m unittest \
  tests_phase_a_stabilization \
  tests_state_io \
  tests_provider_configuration \
  tests_local_llm_start \
  tests_loyal_local_start \
  tests_loyal_gegenprobe \
  tests_isaac20_capabilities \
  tests_isaac20_causal \
  tests_jules_agent \
  tests_isaac_30day_evidence \
  tests_isaac_runtime_audit \
  tests_key_health \
  tests_goal_completion \
  tests_prove_the_kernel \
  tests_sentry_privacy_defaults \
  tests_memory_provenance_and_fallback \
  tests_phase3_memory_experiment \
  tests_phase4_adaptive_memory_selection \
  tests_phase4_llm_countercheck

say "4b/6 Firecrawl-Adaptertests"
"$PYTHON" -m unittest tests.test_firecrawl_client tests.test_firecrawl_research -v

say "5/6 Visual-Watchdog-Tests"
"$PYTHON" -m unittest discover -s scripts/isaac_watch -p 'test_*.py'

say "6/6 Research-Watch-Schreibpfad"
bash -n scripts/publish_research_watch.sh scripts/verify_research_watch.sh
bash scripts/verify_research_watch.sh

if [ "${ISAAC_CI_RUN_EVAL:-0}" = "1" ]; then
  # Eval-Läufe schreiben State und Snapshot: lokal in ein Temp-Verzeichnis leiten,
  # damit data/ und evals/kernel_benchmark_snapshot.json unberührt bleiben.
  say "Zusatz: evals.eval_runner (isoliertes Temp-Verzeichnis)"
  EVAL_TMP=$(mktemp -d)
  trap 'rm -rf "$EVAL_TMP"' EXIT
  mkdir -p "$EVAL_TMP/data" "$EVAL_TMP/evidence" "$EVAL_TMP/evidence_keys" "$EVAL_TMP/evidence_backup"
  ISAAC_DATA_DIR="$EVAL_TMP/data" \
  ISAAC_EVIDENCE_DIR="$EVAL_TMP/evidence" \
  ISAAC_EVIDENCE_KEY_DIR="$EVAL_TMP/evidence_keys" \
  ISAAC_EVIDENCE_BACKUP_DIR="$EVAL_TMP/evidence_backup" \
  ISAAC_BENCHMARK_SNAPSHOT="$EVAL_TMP/kernel_benchmark_snapshot.json" \
    "$PYTHON" -m evals.eval_runner
else
  say "eval_runner übersprungen (ISAAC_CI_RUN_EVAL=1 setzt ihn in Gang)"
fi

say "ERGEBNIS: OK"
