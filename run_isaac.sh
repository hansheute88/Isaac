#!/usr/bin/env sh
# Isaac – ein Startpfad.
#
#   sh run_isaac.sh              → normaler Start
#                                  (Termux: start_termux.sh, sonst: start_alpine.sh)
#   sh run_isaac.sh preview [P]  → Cloud-Vorschau: Dashboard + WebSocket auf einem
#                                  Port (Default 3000), gebunden an 0.0.0.0,
#                                  detached, mit Modell-Vorprüfung vor dem Start
#
# Env (Preview):
#   ISAAC_REQUIREMENTS=requirements.txt   → volle statt requirements-free.txt
#   ISAAC_PREVIEW_BROWSER=1               → zusätzlich Playwright + Chromium
#                                            (bricht laut ab, wenn System-Libs fehlen)
#   ISAAC_DATA_DIR, ISAAC_LOG             → State-/Log-Pfad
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

# 1) .venv nach einem Restore neu aufbauen (venv wird nicht archiviert).
#    Pakete kommen aus einer Requirements-Datei – neue Pflicht-Abhängigkeiten
#    fehlen damit nach einem Restore nicht still.
if [ ! -x .venv/bin/python ]; then
  echo "[Isaac] .venv fehlt → baue neu"
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  REQ="${ISAAC_REQUIREMENTS:-}"
  if [ -z "$REQ" ]; then
    if [ -f requirements-free.txt ]; then
      REQ=requirements-free.txt
    else
      REQ=requirements.txt
    fi
  fi
  echo "[Isaac] Abhängigkeiten aus $REQ"
  .venv/bin/python -m pip install --quiet -r "$REQ"
  # Validierung/Dashboard ist nicht Kernel-Pflicht, wird aber für monitor_api
  # (sanity_check.py) und den MCP-Argument-Guard (tool_runtime → jsonschema)
  # gebraucht; ohne diese Datei startet der Preview-Pfad nicht.
  if [ -f requirements-validation.txt ]; then
    echo "[Isaac] Validierung/Dashboard aus requirements-validation.txt"
    .venv/bin/python -m pip install --quiet -r requirements-validation.txt
  fi
fi
PY="$SCRIPT_DIR/.venv/bin/python"

# 1b) Optional: Browser-Automation (Playwright + Chromium + System-Libs) –
#     nicht in requirements-free.txt, weil die Browser-Binaries nicht archiviert werden.
if [ "${ISAAC_PREVIEW_BROWSER:-0}" = "1" ]; then
  echo "[Isaac] Browser-Automation: Playwright + Chromium"
  if ! "$PY" -m pip install --quiet playwright; then
    echo "[Isaac] FEHLER: Playwright-Installation fehlgeschlagen."
    exit 1
  fi
  if ! "$PY" -m playwright install chromium >/dev/null 2>&1; then
    echo "[Isaac] FEHLER: Chromium-Install (playwright install chromium) fehlgeschlagen."
    echo "[Isaac]         Ohne Browser-Automation: ISAAC_PREVIEW_BROWSER weglassen."
    exit 1
  fi

  # Chromium braucht System-Libs, die im Cloud-Image fehlen – ohne root:
  # eigene apt-Listen + --download-only, entpackt nach runtime/syslibs.
  LIBS="$SCRIPT_DIR/runtime/syslibs"
  if [ ! -f runtime/fonts.conf ] || [ ! -d "$LIBS/usr/lib/x86_64-linux-gnu" ]; then
    echo "[Isaac] System-Libs für Chromium nachziehen (ohne root) …"
    mkdir -p "$LIBS" runtime/fontcache /tmp/isaac-apt/lists/partial /tmp/isaac-apt/cache/archives/partial
    cp /var/lib/dpkg/status /tmp/isaac-apt/dpkg-status 2>/dev/null || touch /tmp/isaac-apt/dpkg-status
    APT_OPTS="-o Dir::State::lists=/tmp/isaac-apt/lists -o Dir::Cache=/tmp/isaac-apt/cache -o Dir::State::status=/tmp/isaac-apt/dpkg-status -o Dir::Etc::sourceparts=/etc/apt/sources.list.d -o APT::Get::List-Cleanup=0 -o APT::Sandbox::User=root"
    APT_LOG="$ISAAC_DATA_DIR/apt-libs.log"
    : > "$APT_LOG"
    if ! apt-get $APT_OPTS update >>"$APT_LOG" 2>&1; then
      echo "[Isaac] FEHLER: apt-Listen nicht abrufbar – System-Libs für Chromium fehlen."
      tail -5 "$APT_LOG" | sed 's/^/         /'
      exit 1
    fi
    # shellcheck disable=SC2086
    if ! apt-get $APT_OPTS install -y --download-only --no-install-recommends \
      libglib2.0-0t64 libnss3 libnspr4 libatk1.0-0t64 libatk-bridge2.0-0t64 libatspi2.0-0t64 \
      libdbus-1-3 libx11-6 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxrandr2 libgbm1 \
      libxcb1 libxkbcommon0 libasound2t64 libdrm2 libexpat1 libpango-1.0-0 libcairo2 \
      libcups2t64 fontconfig fontconfig-config fonts-dejavu-core >>"$APT_LOG" 2>&1; then
      echo "[Isaac] FEHLER: System-Libs nicht ladbar (apt-get --download-only)."
      tail -5 "$APT_LOG" | sed 's/^/         /'
      exit 1
    fi
    UNPACKED=0
    for deb in /tmp/isaac-apt/cache/archives/*.deb; do
      [ -f "$deb" ] || continue
      if ! dpkg-deb -x "$deb" "$LIBS"; then
        echo "[Isaac] FEHLER: Entpacken fehlgeschlagen: $(basename "$deb")"
        exit 1
      fi
      UNPACKED=$((UNPACKED + 1))
    done
    if [ "$UNPACKED" -eq 0 ]; then
      echo "[Isaac] FEHLER: keine Pakete unter /tmp/isaac-apt/cache/archives – nichts entpackt."
      exit 1
    fi
    echo "[Isaac] $UNPACKED Pakete entpackt → $LIBS"
    cat > runtime/fonts.conf <<EOF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <dir>$LIBS/usr/share/fonts</dir>
  <cachedir>$SCRIPT_DIR/runtime/fontcache</cachedir>
</fontconfig>
EOF
  fi
  if [ -d "$LIBS/usr/lib/x86_64-linux-gnu" ]; then
    export LD_LIBRARY_PATH="$LIBS/usr/lib/x86_64-linux-gnu:$LIBS/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export FONTCONFIG_FILE="$SCRIPT_DIR/runtime/fonts.conf"
  fi

  # ldd-Gate: fehlende Libs laut melden statt still ohne Browser zu starten.
  # Geprüft werden alle installierten Chromium-Binaries (voll + headless-shell).
  BINS=""
  for cand in "$HOME"/.cache/ms-playwright/chromium*/chrome-linux*/chrome \
              "$HOME"/.cache/ms-playwright/chromium*/chrome-linux*/headless_shell \
              "$HOME"/.cache/ms-playwright/chromium_headless_shell*/chrome-linux*/headless_shell; do
    if [ -x "$cand" ]; then
      BINS="$BINS $cand"
    fi
  done
  if [ -z "$BINS" ]; then
    echo "[Isaac] FEHLER: kein Chromium-Binary unter \$HOME/.cache/ms-playwright gefunden."
    exit 1
  fi
  MISSING=""
  for bin in $BINS; do
    LDD_LOG="$ISAAC_DATA_DIR/chromium-ldd-$(basename "$bin").txt"
    if ! env LD_LIBRARY_PATH="$LIBS/usr/lib/x86_64-linux-gnu:$LIBS/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
             FONTCONFIG_FILE="$SCRIPT_DIR/runtime/fonts.conf" \
             ldd "$bin" > "$LDD_LOG" 2>&1; then
      echo "[Isaac] FEHLER: ldd-Check für $bin fehlgeschlagen:"
      sed 's/^/         /' "$LDD_LOG"
      exit 1
    fi
    for lib in $(awk '/not found/ {print $1}' "$LDD_LOG" | sort -u); do
      MISSING="$MISSING
         $(basename "$bin"): $lib"
    done
  done
  if [ -n "$MISSING" ]; then
    echo "[Isaac] FEHLER: Chromium fehlen System-Libs:"
    echo "$MISSING"
    echo "[Isaac]         Logs: $ISAAC_DATA_DIR/chromium-ldd-*.txt"
    echo "[Isaac]         Kein Browser nötig? Dann ohne ISAAC_PREVIEW_BROWSER=1 starten."
    exit 1
  fi
  echo "[Isaac] ldd-Check ok: keine fehlenden Libs"
fi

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
# free_cloud.py liest git_commit/git_branch nur aus der Umgebung (Render setzt
# RENDER_GIT_COMMIT). Für den lokalen Preview-Start hier aus git exportieren,
# ohne bereits gesetzte Werte zu überschreiben.
if [ -z "${ISAAC_GIT_COMMIT:-}" ]; then
  HEAD_SHA=$(git rev-parse HEAD 2>/dev/null || true)
  if [ -n "$HEAD_SHA" ]; then
    export ISAAC_GIT_COMMIT="$HEAD_SHA"
  fi
fi
if [ -z "${ISAAC_GIT_BRANCH:-}" ]; then
  HEAD_REF=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)
  if [ -n "$HEAD_REF" ] && [ "$HEAD_REF" != "HEAD" ]; then
    export ISAAC_GIT_BRANCH="$HEAD_REF"
  fi
fi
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
