#!/usr/bin/env bash
# Startet den lokalen LLM-Server (llama.cpp + Qwen2.5-1.5B) für den
# Isaac-Provider `local` auf 127.0.0.1:8080.
#
# Ein Aufruf:   bash scripts/start_local_llm.sh
# Danach Isaac mit:
#   LOCAL_LLM_BASE_URL=http://127.0.0.1:8080/v1/chat/completions
#   LOCAL_LLM_MODEL=isaac-local ACTIVE_PROVIDER=local
#   ISAAC_FREE_CLOUD=1 ISAAC_ALLOW_LOCAL_LLM=1
#
# Das Skript prüft Wheel und Modell und meldet fehlende Teile klar,
# statt still einen Provider-Fehler zu erzeugen.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# LOCAL_LLM_PYTHON erlaubt einen Prüf-Interpreter (z. B. /usr/bin/python3 ohne
# llama_cpp), um den Wheel-fehlt-Pfad nicht-destruktiv auszulösen. Das reale
# venv bleibt dabei unangetastet.
PY="${PYTHON:-${LOCAL_LLM_PYTHON:-$ROOT/.venv/bin/python}}"
MODEL="${LOCAL_LLM_MODEL_FILE:-$HOME/models/qwen2.5-1.5b-instruct-q4_k_m.gguf}"
ALIAS="${LOCAL_LLM_SERVER_ALIAS:-isaac-local}"
PORT="${LOCAL_LLM_SERVER_PORT:-8080}"
THREADS="${LOCAL_LLM_SERVER_THREADS:-2}"
LOG="${LOCAL_LLM_SERVER_LOG:-$ROOT/logs/local-llm-server.log}"
PIDFILE="$ROOT/logs/local-llm-server.pid"
MODEL_URL="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf"

fail() {
  echo "[start_local_llm] FEHLER: $*" >&2
  exit 1
}

[ -x "$PY" ] || fail "Python fehlt: $PY — venv anlegen: python3 -m venv .venv && .venv/bin/pip install llama_cpp_python fastapi uvicorn 'uvicorn[standard]'"
"$PY" -c "import llama_cpp" 2>/dev/null \
  || fail "llama_cpp_python fehlt: $PY -m pip install llama_cpp_python"
[ -f "$MODEL" ] || fail "Modell fehlt: $MODEL — Download: curl -L --fail -o \"$MODEL\" $MODEL_URL"

if curl -sf -m 3 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then
  echo "[start_local_llm] Server läuft bereits auf 127.0.0.1:$PORT"
  exit 0
fi

mkdir -p "$(dirname "$LOG")"
nohup "$PY" -m llama_cpp.server \
  --model "$MODEL" \
  --model_alias "$ALIAS" \
  --host 127.0.0.1 \
  --port "$PORT" \
  --n_ctx "${LOCAL_LLM_SERVER_CTX:-2048}" \
  --n_threads "$THREADS" \
  >> "$LOG" 2>&1 &
echo $! > "$PIDFILE"

for _ in $(seq 1 "${LOCAL_LLM_SERVER_WAIT:-60}"); do
  if curl -sf -m 2 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then
    echo "[start_local_llm] bereit: http://127.0.0.1:$PORT/v1/chat/completions"
    echo "[start_local_llm] Alias: $ALIAS | PID: $(cat "$PIDFILE") | Log: $LOG"
    exit 0
  fi
  sleep 1
done

fail "Server nach ${LOCAL_LLM_SERVER_WAIT:-60} s nicht bereit — Log: $LOG"
