#!/usr/bin/env bash
# Richtet Loyal 6GB (LoyalAI/loyal-6gb, 27B ternary, 6,16 GB GGUF) für den
# Isaac-Provider `local` ein und startet llama-server auf 127.0.0.1:8080.
#
# Ein Aufruf:   bash scripts/start_loyal_local.sh
# Danach Isaac (z. B. in .env.local):
#   ACTIVE_PROVIDER=local
#   LOCAL_LLM_ENABLED=1
#   LOCAL_LLM_BASE_URL=http://127.0.0.1:8080/v1/chat/completions
#   LOCAL_LLM_MODEL=loyal
#   LOCAL_LLM_TIMEOUT=600
#   LOCAL_LLM_MAX_TOKENS=512
#   LOCAL_LLM_CONTEXT_MAX_CHARS=2000
#   LOCAL_LLM_TEMPERATURE=1.0
#   LOCAL_LLM_PRESENCE_PENALTY=1.5
#   LOCAL_LLM_DISABLE_THINKING=1
#
# Wichtig: Der GGUF braucht einen gepatchten llama.cpp-Build (Commit
# 1f1e6cb + runtime/llama-cpp-explicit-post.patch). Ungepatchtes llama.cpp,
# Ollama, LM Studio und Docker Model Runner lehnen die Datei mit
# "unsupported prism.hadamard.sign_mode: explicit-post" ab.
#
# Env:
#   LOYAL_MODEL_DIR     Zielordner für GGUF + runtime/ (Default: $HOME/models/loyal-6gb)
#   LOYAL_GGUF          Pfad zur GGUF-Datei (Default: $LOYAL_MODEL_DIR/loyal-6gb.gguf)
#   LOYAL_LLAMA_DIR     Quell-/Buildordner llama.cpp (Default: $HOME/models/llama.cpp-loyal)
#   LOYAL_LLAMA_SERVER  Pfad zu fertigem gepatchtem llama-server (überspringt Build)
#   LOYAL_DOWNLOAD      1 = fehlende Dateien von Hugging Face laden (Default: 1)
#   LOYAL_GPU           1 = CUDA-Build + GPU-Layers (Default: 0 = CPU)
#   LOYAL_PORT          Port (Default: 8080)
#   LOYAL_CTX           ctx-size (Default: 8192; 262144 braucht ~16 GiB KV-Cache)
#   LOYAL_THREADS       CPU-Threads (Default: nproc bzw. 4)
#   LOYAL_BUILD_JOBS    parallele Build-Jobs (Default: wie LOYAL_THREADS)
#   LOYAL_WAIT          Sekunden bis Server bereit (Default: 180)
#   LOYAL_VERIFY_SHA256 1 = SHA-256 der GGUF prüfen (Default: 1), 0 = nur Größe prüfen
#   LOYAL_GIT / LOYAL_CMAKE / LOYAL_CXX   Tool-Pfade (Default: git / cmake / c++)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL_DIR="${LOYAL_MODEL_DIR:-$HOME/models/loyal-6gb}"
MODEL_FILE="${LOYAL_GGUF:-$MODEL_DIR/loyal-6gb.gguf}"
RUNTIME_DIR="$MODEL_DIR/runtime"
LLAMA_DIR="${LOYAL_LLAMA_DIR:-$HOME/models/llama.cpp-loyal}"
LLAMA_SERVER="${LOYAL_LLAMA_SERVER:-$LLAMA_DIR/build/bin/llama-server}"
PATCH_FILE="$RUNTIME_DIR/llama-cpp-explicit-post.patch"
COMMIT_FILE="$RUNTIME_DIR/llama-cpp-base-commit.txt"
ALIAS="loyal"
PORT="${LOYAL_PORT:-8080}"
CTX="${LOYAL_CTX:-8192}"
GPU="${LOYAL_GPU:-0}"
THREADS="${LOYAL_THREADS:-$(( $(nproc 2>/dev/null || echo 4) ))}"
JOBS="${LOYAL_BUILD_JOBS:-$THREADS}"
WAIT="${LOYAL_WAIT:-180}"
DOWNLOAD="${LOYAL_DOWNLOAD:-1}"
HF_BASE="https://huggingface.co/LoyalAI/loyal-6gb/resolve/main"
MODEL_URL="$HF_BASE/loyal-6gb.gguf"
EXPECTED_BYTES=6163839520
EXPECTED_SHA256=fd6c4ab8bad7bd626b70c14fe139818b2501c54ced96130672afc01aed8ec079
EXPECTED_PATCH_SHA256=ca5c760cb0879a83279f9d0675892b1b8b9e0f7b62a736bb960a87f8784c39b6
EXPECTED_BASE_COMMIT=1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c
VERIFY_SHA256="${LOYAL_VERIFY_SHA256:-1}"
LOG="${LOYAL_SERVER_LOG:-$ROOT/logs/loyal-local-server.log}"
PIDFILE="$ROOT/logs/loyal-local-server.pid"
GIT_BIN="${LOYAL_GIT:-git}"
CMAKE_BIN="${LOYAL_CMAKE:-cmake}"
CXX_BIN="${LOYAL_CXX:-c++}"

fail() {
  echo "[start_loyal_local] FEHLER: $*" >&2
  exit 1
}

info() {
  echo "[start_loyal_local] $*"
}

command -v curl >/dev/null 2>&1 || fail "curl fehlt — Voraussetzung für Download und Server-Check"
case "$VERIFY_SHA256" in
  1|0) ;;
  *) fail "LOYAL_VERIFY_SHA256 muss 0 oder 1 sein (aktuell: $VERIFY_SHA256)" ;;
esac
# 1) Läuft der Loyal-Server schon?
models_json="$(curl -sf -m 3 "http://127.0.0.1:$PORT/v1/models" 2>/dev/null || true)"
if [ -n "$models_json" ]; then
  if printf '%s' "$models_json" | grep -q "\"$ALIAS\""; then
    info "Loyal-Server läuft bereits auf 127.0.0.1:$PORT (Alias: $ALIAS)"
    exit 0
  fi
  fail "Port $PORT ist belegt, aber Alias '$ALIAS' fehlt in /v1/models — anderen Server stoppen oder LOYAL_PORT setzen"
fi

if [ "$VERIFY_SHA256" = "1" ]; then
  if command -v sha256sum >/dev/null 2>&1; then
    SHA256_CMD="sha256sum"
  elif command -v shasum >/dev/null 2>&1; then
    SHA256_CMD="shasum"
  elif command -v openssl >/dev/null 2>&1; then
    SHA256_CMD="openssl"
  else
    fail "SHA-256-Werkzeug fehlt — sha256sum, shasum oder openssl installieren (oder LOYAL_VERIFY_SHA256=0 setzen)"
  fi
fi

# 2) Build nötig? Dann Toolchain früh prüfen (vor dem 6,16-GB-Download).
# Expliziter LOYAL_LLAMA_SERVER gilt als fertiger gepatchter Build. Der
# verwaltete Default-Build braucht Patch-Marker und den passenden GPU-Modus.
NEEDS_BUILD=0
if [ -n "${LOYAL_LLAMA_SERVER:-}" ]; then
  [ -x "$LLAMA_SERVER" ] || NEEDS_BUILD=1
elif [ ! -x "$LLAMA_SERVER" ] || [ ! -f "$LLAMA_DIR/.loyal-patched" ] \
  || [ "$(cat "$LLAMA_DIR/.loyal-build-mode" 2>/dev/null || true)" != "$GPU" ]; then
  NEEDS_BUILD=1
fi
if [ "$NEEDS_BUILD" = "1" ]; then
  command -v "$GIT_BIN" >/dev/null 2>&1 \
    || fail "git fehlt — Build nicht möglich (oder LOYAL_LLAMA_SERVER auf fertigen gepatchten llama-server setzen)"
  command -v "$CMAKE_BIN" >/dev/null 2>&1 \
    || fail "cmake fehlt — Installieren: z. B. 'sudo apt install cmake g++ make' (oder LOYAL_LLAMA_SERVER setzen)"
  command -v "$CXX_BIN" >/dev/null 2>&1 \
    || fail "C++-Compiler fehlt: $CXX_BIN — Installieren: z. B. 'sudo apt install g++ make'"
fi

# 3) Modell von Hugging Face sicherstellen.
download_file() {
  local url="$1" target="$2"
  mkdir -p "$(dirname "$target")"
  info "Lade $(basename "$target") ← $url"
  curl -L --fail --continue-at - --retry 3 -o "$target.part" "$url" \
    || fail "Download fehlgeschlagen: $url"
  mv "$target.part" "$target" \
    || fail "Downloaddatei konnte nicht übernommen werden: $target"
}

if [ ! -f "$MODEL_FILE" ]; then
  if [ "$DOWNLOAD" = "1" ]; then
    download_file "$MODEL_URL" "$MODEL_FILE"
  else
    fail "Modell fehlt: $MODEL_FILE — Download: mkdir -p \"$(dirname "$MODEL_FILE")\" && curl -L --fail -C - -o \"$MODEL_FILE\" $MODEL_URL (oder LOYAL_DOWNLOAD=1 setzen)"
  fi
fi

model_size="$(wc -c < "$MODEL_FILE" 2>/dev/null | tr -d '[:space:]')" \
  || fail "Modell nicht lesbar: $MODEL_FILE"
[ "$model_size" = "$EXPECTED_BYTES" ] \
  || fail "Modell unvollständig: $MODEL_FILE hat $model_size statt $EXPECTED_BYTES Bytes — Download fortsetzen: curl -L --fail -C - -o \"$MODEL_FILE\" $MODEL_URL (oder Datei löschen und Skript neu starten)"

sha256_of() {
  case "$SHA256_CMD" in
    sha256sum) sha256sum "$1" | awk '{print $1}' ;;
    shasum) shasum -a 256 "$1" | awk '{print $1}' ;;
    openssl) openssl dgst -sha256 "$1" | awk '{print $NF}' ;;
    *) return 1 ;;
  esac
}

if [ "$VERIFY_SHA256" = "1" ]; then
  info "Prüfe SHA-256 der GGUF …"
  model_sha256="$(sha256_of "$MODEL_FILE")" \
    || fail "SHA-256-Prüfung fehlgeschlagen: $MODEL_FILE"
  model_sha256="$(printf '%s' "$model_sha256" | tr 'A-F' 'a-f')"
  [[ "$model_sha256" =~ ^[0-9a-f]{64}$ ]] \
    || fail "SHA-256-Prüfung lieferte ungültigen Wert: $MODEL_FILE"
  [ "$model_sha256" = "$EXPECTED_SHA256" ] \
    || fail "Modell-SHA-256 passt nicht: $MODEL_FILE hat $model_sha256 statt $EXPECTED_SHA256 — Datei neu laden (oder löschen und Skript neu starten)"
else
  info "SHA-256-Prüfung übersprungen (LOYAL_VERIFY_SHA256=0) — Größenprüfung bleibt aktiv"
fi

# 4) Gepatchten llama.cpp-Build herstellen (nur einmal).
if [ "$NEEDS_BUILD" = "1" ]; then
  if [ ! -f "$COMMIT_FILE" ] || [ ! -f "$PATCH_FILE" ]; then
    if [ "$DOWNLOAD" = "1" ]; then
      [ -f "$COMMIT_FILE" ] || download_file "$HF_BASE/runtime/llama-cpp-base-commit.txt" "$COMMIT_FILE"
      [ -f "$PATCH_FILE" ] || download_file "$HF_BASE/runtime/llama-cpp-explicit-post.patch" "$PATCH_FILE"
    else
      fail "Runtime-Dateien fehlen in $RUNTIME_DIR (llama-cpp-base-commit.txt, llama-cpp-explicit-post.patch) — LOYAL_DOWNLOAD=1 setzen oder aus https://huggingface.co/LoyalAI/loyal-6gb/tree/main/runtime laden"
    fi
  fi
  BASE_COMMIT="$(tr -d '[:space:]' < "$COMMIT_FILE")"
  [ -n "$BASE_COMMIT" ] || fail "Basis-Commit in $COMMIT_FILE ist leer"
  [ "$BASE_COMMIT" = "$EXPECTED_BASE_COMMIT" ] \
    || fail "llama.cpp-Basis-Commit passt nicht: $COMMIT_FILE nennt $BASE_COMMIT statt $EXPECTED_BASE_COMMIT"
  if [ "$VERIFY_SHA256" = "1" ]; then
    info "Prüfe SHA-256 des Runtime-Patches …"
    patch_sha256="$(sha256_of "$PATCH_FILE")" \
      || fail "SHA-256-Prüfung fehlgeschlagen: $PATCH_FILE"
    patch_sha256="$(printf '%s' "$patch_sha256" | tr 'A-F' 'a-f')"
    [[ "$patch_sha256" =~ ^[0-9a-f]{64}$ ]] \
      || fail "SHA-256-Prüfung lieferte ungültigen Wert: $PATCH_FILE"
    [ "$patch_sha256" = "$EXPECTED_PATCH_SHA256" ] \
      || fail "Runtime-Patch-SHA-256 passt nicht: $PATCH_FILE hat $patch_sha256 statt $EXPECTED_PATCH_SHA256 — Runtime-Datei neu laden (oder löschen und Skript neu starten)"
  fi
  if [ ! -d "$LLAMA_DIR/.git" ]; then
    mkdir -p "$LLAMA_DIR"
    "$GIT_BIN" -C "$LLAMA_DIR" init -q
    "$GIT_BIN" -C "$LLAMA_DIR" remote add origin "https://github.com/ggml-org/llama.cpp.git"
  fi
  llama_status="$("$GIT_BIN" -C "$LLAMA_DIR" status --porcelain -- . \
    ':(exclude).loyal-patched' ':(exclude).loyal-build-mode')" \
    || fail "git status fehlgeschlagen: $LLAMA_DIR"
  [ -z "$llama_status" ] \
    || fail "llama.cpp-Checkout hat lokale Änderungen: $LLAMA_DIR — bitte Änderungen sichern/entfernen oder frisches LOYAL_LLAMA_DIR setzen"
  if [ ! -f "$LLAMA_DIR/.loyal-patched" ] || [ ! -x "$LLAMA_SERVER" ] \
    || [ "$(cat "$LLAMA_DIR/.loyal-build-mode" 2>/dev/null || true)" != "$GPU" ]; then
    info "Hole llama.cpp @ $BASE_COMMIT"
    "$GIT_BIN" -C "$LLAMA_DIR" fetch --depth 1 origin "$BASE_COMMIT" \
      || fail "git fetch fehlgeschlagen (Commit $BASE_COMMIT) — Netz/Repo prüfen"
    # Ohne --force: der Status-Check oben darf lokale Änderungen nie überschreiben.
    "$GIT_BIN" -C "$LLAMA_DIR" checkout -q FETCH_HEAD \
      || fail "git checkout fehlgeschlagen"
    info "Wende Loyal-Patch an: $PATCH_FILE"
    "$GIT_BIN" -C "$LLAMA_DIR" apply "$PATCH_FILE" \
      || fail "Patch passt nicht auf Commit $BASE_COMMIT — $PATCH_FILE"
    cmake_args=(-S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_CURL=OFF -DCMAKE_CXX_COMPILER="$CXX_BIN")
    if [ "$GPU" = "1" ]; then
      cmake_args+=(-DGGML_CUDA=ON)
    else
      cmake_args+=(-DGGML_CUDA=OFF)
    fi
    "$CMAKE_BIN" "${cmake_args[@]}" \
      || fail "cmake-Konfiguration fehlgeschlagen (LOYAL_GPU=1 braucht CUDA-Toolkit; LOYAL_GPU=0 baut CPU)"
    info "Baue llama-server ($JOBS Jobs, GPU=$GPU) — dauert einige Minuten"
    "$CMAKE_BIN" --build "$LLAMA_DIR/build" -j "$JOBS" --target llama-server \
      || fail "Build fehlgeschlagen"
    touch "$LLAMA_DIR/.loyal-patched"
    printf '%s\n' "$GPU" > "$LLAMA_DIR/.loyal-build-mode"
  fi
  [ -x "$LLAMA_SERVER" ] || fail "llama-server nach Build nicht gefunden: $LLAMA_SERVER"
fi

if [ "$GPU" = "1" ]; then
  GPU_LAYERS="${LOYAL_GPU_LAYERS:-99}"
else
  GPU_LAYERS="${LOYAL_GPU_LAYERS:-0}"
fi

# 5) Server im Hintergrund starten (empfohlene Sampling-Werte des Modell-Cards).
mkdir -p "$(dirname "$LOG")" "$(dirname "$PIDFILE")"
info "Starte llama-server (Alias: $ALIAS, ctx: $CTX, gpu-layers: $GPU_LAYERS, threads: $THREADS)"
server_args=(
  --model "$MODEL_FILE"
  --alias "$ALIAS"
  --ctx-size "$CTX"
  --gpu-layers "$GPU_LAYERS"
  --threads "$THREADS"
  --jinja
  --reasoning-format deepseek
  --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 1.5
  --host 127.0.0.1 --port "$PORT"
)
if [ "$GPU" = "1" ]; then
  server_args+=(--flash-attn on)
fi
nohup "$LLAMA_SERVER" "${server_args[@]}" >> "$LOG" 2>&1 &
SERVER_PID=$!
echo "$SERVER_PID" > "$PIDFILE"

for _ in $(seq 1 "$WAIT"); do
  if curl -sf -m 2 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then
    info "bereit: http://127.0.0.1:$PORT/v1/chat/completions"
    info "Alias: $ALIAS | PID: $(cat "$PIDFILE") | Log: $LOG"
    cat <<EOF

Isaac (z. B. in .env.local):
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:$PORT/v1/chat/completions
LOCAL_LLM_MODEL=$ALIAS
LOCAL_LLM_TIMEOUT=600
LOCAL_LLM_MAX_TOKENS=512
LOCAL_LLM_CONTEXT_MAX_CHARS=2000
LOCAL_LLM_TEMPERATURE=1.0
LOCAL_LLM_PRESENCE_PENALTY=1.5
LOCAL_LLM_DISABLE_THINKING=1
EOF
    exit 0
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    rm -f "$PIDFILE"
    fail "llama-server vorzeitig beendet — Log: $LOG
$(tail -n 8 "$LOG" 2>/dev/null || true)"
  fi
  sleep 1
done

kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true
rm -f "$PIDFILE"
fail "Server nach ${WAIT}s nicht bereit — Log: $LOG (Laden eines 27B-Modells kann dauern: LOYAL_WAIT erhöhen)"
