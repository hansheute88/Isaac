#!/usr/bin/env sh
# Isaac – ein Startpfad.
#
#   sh run_isaac.sh              → normaler Start
#                                  (Termux: start_termux.sh, sonst: start_alpine.sh)
#   sh run_isaac.sh preview [P]  → Cloud-Vorschau: Dashboard + WebSocket auf einem
#                                  Port (Default 3000), gebunden an 0.0.0.0,
#                                  detached, mit Modell-Vorprüfung vor dem Start
#
# Stop (Preview): kill "$(cat runtime/isaac.pid)"
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if [ "${1:-}" != "preview" ]; then
  if [ -x /data/data/com.termux/files/usr/bin/bash ] && command -v termux-wake-lock >/dev/null 2>&1; then
    exec /data/data/com.termux/files/usr/bin/bash "$SCRIPT_DIR/start_termux.sh" "$SCRIPT_DIR"
  else
    exec sh "$SCRIPT_DIR/start_alpine.sh" "$SCRIPT_DIR"
  fi
fi

cd "$SCRIPT_DIR"

PORT="${2:-${MONITOR_HTTP_PORT:-3000}}"
export ISAAC_BIND_HOST=0.0.0.0
export ISAAC_UNIFIED_PORT=1
export MONITOR_HTTP_PORT="$PORT"
export DASHBOARD_PORT="$PORT"
export ISAAC_DATA_DIR="${ISAAC_DATA_DIR:-/tmp/isaac-laufzeit}"

mkdir -p "$ISAAC_DATA_DIR" logs runtime

if [ ! -f .env ]; then
  echo "[Isaac] FEHLER: .env fehlt (kein Provider-Key)."
  echo "[Isaac]         .env.example kopieren und Keys eintragen."
  exit 1
fi

# 1) .venv nach einem Restore neu aufbauen (venv wird nicht archiviert)
if [ ! -x .venv/bin/python ]; then
  echo "[Isaac] .venv fehlt → baue neu"
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet aiohttp websockets python-dotenv Flask sentry-sdk
fi
PY="$SCRIPT_DIR/.venv/bin/python"

# 2) Modell-Wahl prüfen, BEVOR der Kernel startet.
#    Nutzt key_health.py (dieselben Probes wie das Startup) – Keys werden nie ausgegeben.
set +e
"$PY" - <<'PYCHECK'
import os
import sys

sys.path.insert(0, os.getcwd())

try:
    from dotenv import load_dotenv

    # Expliziter Pfad: find_dotenv() hat in einem Heredoc keinen Frame.
    load_dotenv(".env")
except Exception as exc:
    print(f"[Isaac] WARNUNG: .env nicht ladbar ({type(exc).__name__})")

from key_health import MISSING, MODEL_MISSING, PROBES, UNAUTHORIZED, probe_provider

active = (os.getenv("ACTIVE_PROVIDER") or "openrouter").strip().lower()
probe = next((p for p in PROBES if p.provider == active), None)
if probe is None:
    print(f"[Isaac] Modell-Check: kein Prüfpfad für ACTIVE_PROVIDER='{active}' – übersprungen")
    sys.exit(0)

model = next((os.getenv(k, "").strip() for k in probe.model_env if os.getenv(k, "").strip()), "")
try:
    row = probe_provider(probe, timeout=8.0)
except Exception as exc:
    print(f"[Isaac] Modell-Check nicht möglich ({type(exc).__name__}) – Start läuft weiter")
    sys.exit(0)

status = row.get("status")
detail = row.get("detail", "")

if status == MODEL_MISSING:
    print(f"[Isaac] FEHLER: Modell '{model}' ist bei {active} nicht verfügbar.")
    print(f"[Isaac]         {detail}")
    print("[Isaac]         Freien Slug wählen und OPENROUTER_MODEL in .env korrigieren.")
    sys.exit(3)
if status in {UNAUTHORIZED, MISSING}:
    print(f"[Isaac] FEHLER: Key für {active} fehlt oder wird abgelehnt.")
    print(f"[Isaac]         {detail}")
    sys.exit(4)
if status == "unreachable":
    print(f"[Isaac] WARNUNG: {active} nicht erreichbar ({detail}) – Start läuft weiter")
    sys.exit(0)

print(f"[Isaac] Modell-Check ok: {active} / {model or '(kein Modell gesetzt)'}")
sys.exit(0)
PYCHECK
CHECK_EXIT=$?
set -e
if [ "$CHECK_EXIT" -ne 0 ]; then
  echo "[Isaac] Abbruch: Modell-/Key-Vorprüfung fehlgeschlagen (Exit $CHECK_EXIT)"
  exit "$CHECK_EXIT"
fi

# 3) Alte Instanz beenden (nur unsere eigene PID-Datei, keine Muster-Kills)
if [ -f runtime/isaac.pid ]; then
  OLD_PID=$(cat runtime/isaac.pid 2>/dev/null || true)
  if [ -n "${OLD_PID:-}" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "[Isaac] beende alte Instanz PID $OLD_PID"
    kill "$OLD_PID" 2>/dev/null || true
    sleep 2
  fi
fi

# 4) Starten
LOG="${ISAAC_LOG:-logs/isaac-preview.log}"
nohup "$PY" isaac_core.py > "$LOG" 2>&1 &
PID=$!
echo "$PID" > runtime/isaac.pid
echo "[Isaac] PID $PID → Log: $LOG"

# 5) Warten, bis /healthz wirklich antwortet
i=0
while [ "$i" -lt 40 ]; do
  sleep 3
  i=$((i + 1))
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/healthz" -o /dev/null 2>/dev/null; then
    echo "[Isaac] bereit nach $((i * 3))s"
    echo "[Isaac] Dashboard: http://0.0.0.0:$PORT/   WS: ws://0.0.0.0:$PORT/ws"
    echo "[Isaac] Health:    http://127.0.0.1:$PORT/healthz"
    exit 0
  fi
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "[Isaac] FEHLER: Prozess beendet – letzte Logzeilen:"
    tail -20 "$LOG" || true
    exit 1
  fi
done

echo "[Isaac] FEHLER: kein Health-Response nach 120s – Log prüfen: $LOG"
tail -20 "$LOG" || true
exit 1
