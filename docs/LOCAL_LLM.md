# Lokale LLMs für Isaac (Ollama, vLLM, SGLang, LM Studio)

Isaac ist **lokal-first**. Dieser Guide erklärt, wie du einen **eigenen** LLM-Server an den Relay-Provider `local` (OpenAI-kompatibel) oder an Ollama anbindest.

Es gibt **keinen** neuen Kernel-Pfad und **kein** Agent-Framework. Der Server ist ein externer Prozess; Isaac behält:

```text
classify → retrieve → strategy → task → execute → evaluate → memory
```

## Wann was?

| Backend | Isaac-Provider | Wann |
|---------|----------------|------|
| **Ollama** | `ACTIVE_PROVIDER=ollama` | Einfach lokal, native Ollama-API |
| **LM Studio / vLLM / SGLang / llama.cpp server / LocalAI** | `ACTIVE_PROVIDER=local` | OpenAI Chat Completions (`/v1/chat/completions`) |
| **Groq / Gemini / OpenRouter free** | siehe [FREE_HOSTING.md](FREE_HOSTING.md) | Online ohne eigenen GPU-Server |

**vLLM** und **SGLang** (u. a. über [openlm.ai/projects](https://openlm.ai/projects/)) sind optionale **Serving-Engines** hinter dem bestehenden `local`-Slot — kein OpenLM-Cloud-Zwang.

## Env-Vertrag für `local` (openai_compat)

| Variable | Rolle |
|----------|--------|
| `ACTIVE_PROVIDER=local` | Primary = lokaler OpenAI-Compat-Slot |
| `LOCAL_LLM_ENABLED=1` | Provider aktiv (Default: an) |
| `LOCAL_LLM_BASE_URL` | **Volle** Chat-Completions-URL (siehe unten) |
| `LOCAL_LLM_MODEL` | Exakter Model-Name, den der Server serviert |
| `LOCAL_LLM_API_KEY` | Optional; die meisten lokalen Server brauchen keinen Key |
| `LOCAL_LLM_TIMEOUT` | Default 180s (größere Modelle brauchen oft länger) |
| `LOCAL_LLM_MAX_TOKENS` | Antwort-Deckel für Loopback-Modelle (Default 320) |
| `LOCAL_LLM_CONTEXT_MAX_CHARS` | Kontext-Budget im Prompt (Default 480 Zeichen) |
| `LOCAL_LLM_TEMPERATURE` | Optional; überschreibt 0.3 (z. B. `1.0` für Loyal 6GB) |
| `LOCAL_LLM_PRESENCE_PENALTY` | Optional; z. B. `1.5` (Loyal 6GB) |
| `LOCAL_LLM_DISABLE_THINKING` | `1` = sendet `chat_template_kwargs.enable_thinking=false` (Qwen3/Loyal) |
| `LOCAL_LLM_STOP` | Optional; `none` = keine Standard-Stopps (mehrzeilige Antworten) |

### Kleine CPU-Modelle (Qwen 1.5B, 2 Threads)

Auf einer 2-CPU-Box ohne GPU generiert ein Qwen2.5-1.5B (Q4_K_M) nur
~1 Token/s und ~22–40 Tokens/s Prompt-Eval. Für Loopback-Provider gilt
deshalb automatisch:

- **Kurze Systemvorgabe:** `relay.py` ersetzt den langen Kernel-Prompt
durch eine kompakte Vorgabe (Rolle, Deutsch, knapp, keine erfundenen
  Fakten) — Prompt-Eval bleibt bei ~0.1–0.2 s pro Token.
- **Kontext-Budget:** `isaac_core.py` kürzt den Kontextblock auf
  `LOCAL_LLM_CONTEXT_MAX_CHARS`; die Nutzerfrage bleibt vollständig.
  Ohne Budget sprengten ~1100 Kontext-Tokens den Prompt-Eval (>180 s).
- **Stopp am Absatzende:** `stop = ["\n\n", "\nUser:", "<|im_end|>"]`
  beendet das Modell nach 1–3 Sätzen statt nach `LOCAL_LLM_MAX_TOKENS`.
- **Ehrlicher Fallback:** Ist der lokale Server nicht erreichbar, läuft
  ein Lauf ins Zeitlimit oder liefert leer, antwortet Isaac mit einer
  klaren Auskunft (oder einer deterministischen Mini-Rechnung) — nie mit
  „Timeout“, `[RELAY]`- oder Provider-Fehlertexten.

Gemessen (Qwen2.5-1.5B-Instruct Q4_K_M, 2 Threads, n_ctx 2048):

| Fall | Prompt-Tokens | Dauer | Antwort |
|------|---------------|-------|---------|
| Direkt „Was ist 2+2?“ | 77 | 8–13 s | „2+2 ist 4.“ |
| Dashboard „Was ist 2+2?“ | 157–305 | 47–101 s | „2 + 2 ist 4.“ |


### Lokales Modell starten (ein Befehl)

`scripts/start_local_llm.sh` startet den Server (Qwen2.5-1.5B, Alias
`isaac-local`, Port 8080) und prüft vorher Wheel und Modell:

```bash
bash scripts/start_local_llm.sh
# bereit: http://127.0.0.1:8080/v1/chat/completions
```

Fehlt etwas, meldet das Skript klar, was fehlt und wie es zu holen ist
(`pip install llama_cpp_python` / `curl -L --fail -o "$HOME/models/…" <GGUF-URL>`).
Ist der Server schon erreichbar, beendet es sich ohne zweiten Prozess.

Ohne laufenden Server und ohne Cloud-Key antwortet Isaac im Dashboard mit
einer verständlichen deutschen Auskunft (oder einer deterministischen
Mini-Rechnung) — nicht mit `[RELAY]`-/Provider-Fehlertexten.

### Fehlerpfade prüfen (ohne das venv zu zerstören)

Ein echtes Deinstallieren von `llama_cpp_python` würde das venv zerstören.
Deshalb löst `LOCAL_LLM_PYTHON` den Wheel-Pfad mit einem Prüf-Interpreter
ohne `llama_cpp` aus:

```bash
# Wheel/Paket fehlt → FEHLER + Installationshinweis, Exit 1
LOCAL_LLM_PYTHON=/usr/bin/python3 bash scripts/start_local_llm.sh; echo "exit=$?"

# Modell fehlt → FEHLER + Download-Befehl, Exit 1
LOCAL_LLM_MODEL_FILE=/tmp/gibt-es-nicht.gguf bash scripts/start_local_llm.sh; echo "exit=$?"

# Regressionstest der beiden Fehlerpfade
.venv/bin/python -m unittest tests_local_llm_start
```

Das reale venv, die installierten Pakete, das GGUF und der laufende Kernel
bleiben dabei unverändert. Beide Fehlerpfade enden vor jedem Serverstart —
es entsteht kein zweiter Prozess und kein Provider-Fehler im Dashboard.

### Wichtig: volle URL, nicht API-Root

Isaac postet `base_url` **unverändert** (kein Anhängen von `/chat/completions`).

| Korrekt | Falsch |
|---------|--------|
| `http://127.0.0.1:8000/v1/chat/completions` | `http://127.0.0.1:8000/v1` |
| `http://127.0.0.1:30000/v1/chat/completions` | `http://127.0.0.1:30000` |

Loopback (`127.0.0.1` / `localhost` / `::1`) → **kein API-Key nötig**.  
Cloud-URLs brauchen einen echten Key.

Free-PaaS (`ISAAC_FREE_CLOUD=1`) deaktiviert Loopback-Ollama/`local` standardmäßig. Nur setzen:

```bash
ISAAC_ALLOW_LOCAL_LLM=1
```

wenn der Endpoint von dort **wirklich erreichbar** ist (sonst hängt der Fallback).

## Rezept: vLLM (typisch Port 8000)

Server (Owner-Maschine, GPU) — illustrativ, nicht im Isaac-Repo gebündelt:

```bash
# python -m vllm.entrypoints.openai.api_server \
#   --model <HF-or-local-path> \
#   --served-model-name my-model \
#   --port 8000
```

Isaac (`.env` / `.env.local`, nicht committen mit privaten Pfaden):

```bash
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:8000/v1/chat/completions
LOCAL_LLM_MODEL=my-model
LOCAL_LLM_TIMEOUT=180
```

`LOCAL_LLM_MODEL` muss exakt dem `--served-model-name` bzw. der geladenen Model-ID entsprechen.

## Rezept: SGLang (typisch Port 30000)

```bash
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:30000/v1/chat/completions
LOCAL_LLM_MODEL=<served-model-name>
LOCAL_LLM_TIMEOUT=180
```

## Rezept: LM Studio (Default-Port 1234)

```bash
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:1234/v1/chat/completions
LOCAL_LLM_MODEL=local-model   # in LM Studio angezeigter Name
```

## Rezept: Ollama (separater Provider)

```bash
ACTIVE_PROVIDER=ollama
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:1.5b
OLLAMA_TIMEOUT=300
```

Ollama nutzt **nicht** `LOCAL_LLM_*` (native `/api/chat`).

## Smoke-Checks (vor / mit Isaac)

1. Modelle listen (Port anpassen):

```bash
curl -s http://127.0.0.1:8000/v1/models
# bzw. :30000 für SGLang, :1234 für LM Studio
```

2. Chat Completions mit demselben Model-String wie in `LOCAL_LLM_MODEL`:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "my-model",
    "messages": [
      {"role": "system", "content": "Du bist knapp."},
      {"role": "user", "content": "Was ist 2+2?"}
    ],
    "max_tokens": 64,
    "temperature": 0.3
  }'
```

3. Isaac starten, Primary prüfen, kurzen Non-Tool-Chat senden (`Was ist 2+2?`).
4. Server stoppen → klare Meldung, dass lokales LLM nicht erreichbar ist (kein Crash).

Optional ohne Env: Provider per Dashboard/API upserten (`provider_type=openai_compat`, volle `base_url`, Model, `is_default=true`). Persistenz: `data/provider_settings.json`.

## Rezept: llama.cpp-Python-Server ohne Root (CPU, Cloud-Devcontainer)

Für Umgebungen ohne GPU und ohne `sudo` (z. B. Devcontainer/VM): `llama_cpp.server`
spricht die OpenAI-API auf Loopback, das Modell liegt außerhalb des Repos.

```bash
# 1. Wheel (CPU) in das Projekt-venv — kein Compiler nötig
.venv/bin/pip install llama-cpp-python \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
\.venv/bin/pip install fastapi "uvicorn[standard]" sse-starlette pydantic-settings starlette_context

# 2. Kleines GGUF (~0.5 GB) nach $HOME/models (nicht ins Repo)
mkdir -p "$HOME/models"
curl -L -o "$HOME/models/qwen2.5-0.5b-instruct-q4_k_m.gguf" \
  https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf

# 3. OpenAI-kompatibler Server auf Loopback
nohup .venv/bin/python -m llama_cpp.server \
  --model "$HOME/models/qwen2.5-0.5b-instruct-q4_k_m.gguf" \
  --model_alias isaac-local --host 127.0.0.1 --port 8080 \
  --n_ctx 2048 --n_threads 2 > logs/local-llm.log 2>&1 &
```

Isaac-Env für diesen Slot:

```bash
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:8080/v1/chat/completions
LOCAL_LLM_MODEL=isaac-local
LOCAL_LLM_TIMEOUT=120
LOCAL_LLM_MAX_TOKENS=320
ISAAC_ALLOW_LOCAL_LLM=1
```

`LOCAL_LLM_MAX_TOKENS` (Default 320) begrenzt nur keylose Loopback-Provider:
Cloud-Provider behalten 1200. Ohne den Deckel erzeugte der CPU-Server 1.2k
Tokens, riss `LOCAL_LLM_TIMEOUT` und Isaac antwortete nur "Timeout".

**Nur ein Server-Prozess gleichzeitig:** Zwei gestartete `llama_cpp.server`
belegen je ~0.5–2 GB RSS. Bei 3.9 GB RAM thrashd die Page-Cache, die
Generierung fällt von ~17 auf ~2 Tokens/s. Vor dem Neustart PID aus der
pid-Datei prüfen und beenden.

Richtwerte CPU (2 Kerne, 0.5B Q4): Prompt-Eval ~55 tok/s, Generierung ~1 tok/s.
Ein Chat-Turn mit ~1400 Tokens Systemprompt dauert ~45 s. Isaacs Provider-Timeout
(`LOCAL_LLM_TIMEOUT`) muss das abdecken; `relay.timeout_for()` übernimmt ihn für
Fallback-Läufe.

Hinweis: Wheel, Modell und Server-Prozess liegen **außerhalb** des Repos und
überleben kein Archiv/Restore — nach dem Wiederherstellen Schritte 1–3 wiederholen.

## Rezept: Loyal 6GB (`LoyalAI/loyal-6gb`, 27B ternary, 6,16 GB)

Loyal 6GB ist ein 27B-Modell (Basis Qwen3.8-27B) in einem 6,16-GB-GGUF
(Apache 2.0, erster Checkpoint — der Anbieter trainiert weiter). Die Gewichte
liegen rotiert (Hadamard-Basis, `explicit-post`). Deshalb braucht es einen
**gepatchten** llama.cpp-Build (Commit `1f1e6cb` +
`runtime/llama-cpp-explicit-post.patch`):

- **Docker Model Runner (`docker model run hf.co/LoyalAI/loyal-6gb`) funktioniert nicht:**
  Docker nutzt ungepatchtes `llama-server`; das Laden bricht ab mit
  `unsupported prism.hadamard.sign_mode: explicit-post`.
- **Ollama, LM Studio und Standard-llama.cpp funktionieren nicht** (gleicher Fehler).

### Einrichten und starten

`scripts/start_loyal_local.sh` lädt GGUF + Patch von Hugging Face, prüft
Größe und SHA-256 der GGUF (`fd6c4ab8bad7bd626b70c14fe139818b2501c54ced96130672afc01aed8ec079`)
sowie Basis-Commit (`1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c`) und SHA-256 des
Runtime-Patches (`ca5c760cb0879a83279f9d0675892b1b8b9e0f7b62a736bb960a87f8784c39b6`),
baut llama.cpp am gepinnten Commit mit Patch und startet `llama-server` auf
`127.0.0.1:8080` (Alias `loyal`, empfohlene Sampling-Werte des Modell-Cards).
Ein normaler Start:

```bash
bash scripts/start_loyal_local.sh
# bereit: http://127.0.0.1:8080/v1/chat/completions
```

Im Standard (SHA-256 aktiv) bricht eine geänderte oder beschädigte GGUF vor
dem Build mit einer Fehlermeldung ab; dasselbe gilt für einen geänderten
Runtime-Patch oder einen anderen Basis-Commit. `LOYAL_VERIFY_SHA256=0`
überspringt nur die Hashes; die Größenprüfung bleibt aktiv.

Voraussetzungen auf dem Gerät: `git`, `cmake`, C++-Compiler, `curl` sowie für
die Standardprüfung ein SHA-256-Werkzeug (`sha256sum`, `shasum` oder
`openssl`), ~7 GB frei (6,16 GB GGUF + Build), ~8 GB RAM (6,16 GB Gewichte +
KV-Cache; `--ctx-size 8192` ≈ 0,5 GiB KV, die vollen 262144 ≈ 16 GiB).
`LOYAL_GPU=1` baut mit CUDA (`--flash-attn on`, `--gpu-layers 99`); ein Wechsel
des GPU-Modus baut den verwalteten Build neu. `LOYAL_LLAMA_SERVER` überspringt
den Build mit einem fertigen gepatchten `llama-server` (wird als gepatcht
angenommen).
Weitere Knöpfe: `LOYAL_MODEL_DIR`, `LOYAL_LLAMA_DIR`, `LOYAL_CTX`, `LOYAL_PORT`,
`LOYAL_THREADS`, `LOYAL_WAIT`, `LOYAL_DOWNLOAD=0` (nichts laden).

### Isaac-Env

```bash
ACTIVE_PROVIDER=local
LOCAL_LLM_ENABLED=1
LOCAL_LLM_BASE_URL=http://127.0.0.1:8080/v1/chat/completions
LOCAL_LLM_MODEL=loyal
LOCAL_LLM_TIMEOUT=600
LOCAL_LLM_MAX_TOKENS=512
LOCAL_LLM_CONTEXT_MAX_CHARS=2000
LOCAL_LLM_TEMPERATURE=1.0
LOCAL_LLM_PRESENCE_PENALTY=1.5
LOCAL_LLM_DISABLE_THINKING=1
```

- `LOCAL_LLM_DISABLE_THINKING=1`: Loyal denkt sonst vor der Antwort
  (`enable_thinking` ist Standard). Bei Isaacs lokalem Budget (`max_tokens`)
  bliebe sonst keine sichtbare Antwort übrig. Wer Thinking will, setzt den
  Schalter auf `0`, `LOCAL_LLM_MAX_TOKENS` auf ~2048 und `LOCAL_LLM_TIMEOUT`
  höher.
- `LOCAL_LLM_TEMPERATURE=1.0` und `LOCAL_LLM_PRESENCE_PENALTY=1.5` sind die
  Werte des Modell-Cards. Ohne Env bleiben die Defaults (0.3, kein Penalty).
- `LOCAL_LLM_STOP`: Standard stoppt am Absatzende
  (`\n\n`, `\nUser:`, `<|im_end|>`). Für mehrzeilige/Markdown-Antworten
  `LOCAL_LLM_STOP=none` setzen.
- Tempo: Auf CPU (keine GPU) läuft das Modell mit wenigen Tokens/s
  (Richtwerte Dritter: ~2–7 Tokens/s je nach Kernen); Prompt-Eval ist dort
  teuer, deshalb `LOCAL_LLM_CONTEXT_MAX_CHARS` niedrig halten (Default 480)
  und `LOCAL_LLM_TIMEOUT` groß genug. Mit GPU deutlich schneller.

### Gegenprobe: sechs Testfragen

`scripts/loyal_gegenprobe.py` stellt sechs feste Testfragen (T1–T6:
Erklären, Rechnen, Fakten/Unsicherheit, JSON, Python-Funktion, Code-Fehler)
direkt an den lokalen OpenAI-Compat-Endpoint und sammelt Antwort, Latenz und
`finish_reason`:

```bash
./scripts/loyal_gegenprobe.py
# optional: ./scripts/loyal_gegenprobe.py --json --out logs/loyal-gegenprobe.json
```

Das Skript nutzt `LOCAL_LLM_BASE_URL` (Default `http://127.0.0.1:8080/v1/chat/completions`),
`LOCAL_LLM_MODEL` (Default `loyal`), `LOCAL_LLM_TIMEOUT` (Default 600 s),
`LOCAL_LLM_MAX_TOKENS` (Default 512) sowie die Sampling-Variablen
`LOCAL_LLM_TEMPERATURE`, `LOCAL_LLM_PRESENCE_PENALTY`,
`LOCAL_LLM_DISABLE_THINKING`, `LOCAL_LLM_STOP` und optional `LOCAL_LLM_API_KEY`.
Ohne Env gelten die Loyal-Empfehlungen (Temperatur 1.0, Presence-Penalty 1.5,
Thinking aus). Für die Baseline dieselben Variablen mit deren Werten setzen.

Pass/Fail-Regeln:

- **PASS je Frage:** HTTP 200, gültige OpenAI-Antwort, nicht leerer Text,
  `finish_reason=stop` und Antwort innerhalb des Timeouts.
- **HTTP-Fehler:** sofortiger Abbruch.
- **Timeout oder Verbindungsfehler:** nach zwei Abbrüchen wird gestoppt.
- **Leer/ungültig:** mehr als 10 % der Antworten beenden den Lauf
  (bei sechs Fragen löst schon eine leere/ungültige Antwort ab).
- **`finish_reason != stop`:** Frage und Gesamtlauf gelten als FAIL.

`GESAMT: PASS` erscheint nur, wenn alle sechs Fragen bestanden wurden und kein
Abbruch vorliegt. Die inhaltliche Bewertung nach der Rubrik (Korrektheit,
Format, Bindung, Deutsch, Kürze) bleibt manuell; der Bericht enthält alle
Rohantworten. Tests: `python -m unittest tests_loyal_gegenprobe`.

## Typische Fehler

| Symptom | Ursache | Fix |
|---------|---------|-----|
| 404 / leere Antwort / falscher Pfad | `base_url` nur `/v1` oder Host ohne `/v1/chat/completions` | Volle Completions-URL setzen |
| 400/404 Model | `LOCAL_LLM_MODEL` ≠ Server-Name | `/v1/models` und exakten Namen kopieren |
| „Local LLM nicht erreichbar“ | Server down / falscher Port | Server starten, Port prüfen |
| Local erscheint disabled auf Free-PaaS | Loopback-Guard | Cloud-Keys nutzen **oder** erreichbaren Endpoint + `ISAAC_ALLOW_LOCAL_LLM=1` |
| Auth-Fehler | Server verlangt Bearer | `LOCAL_LLM_API_KEY` setzen |

## Architekturgrenze

- **GRÜN (Relay):** spricht den Server an; führt aus, entscheidet nicht neu über Tools.
- **ROT (Kernel):** Classification / Strategy bleiben autoritativ.
- Stärkeres lokales Modell darf **nicht** zu opportunistischen Tools im normalen Chat führen.
- Isaac **installiert und trainiert** vLLM/SGLang nicht; das bleibt Owner-Infrastruktur.

## Verwandte Dateien

| Datei | Rolle |
|-------|--------|
| `config.py` | Provider `local`, `LOCAL_LLM_*`, `allows_missing_api_key` |
| `relay.py` | `_openai_compat` |
| `.env.example` | Beispiel-Env |
| `docs/FREE_HOSTING.md` | Free Cloud vs. Gerät |
| `scripts/start_local_llm.sh` | Kleines lokales Modell (Qwen2.5-1.5B) starten |
| `scripts/start_loyal_local.sh` | Loyal 6GB (gepatchtes llama.cpp) laden, bauen, starten |
| `tests_provider_configuration.py` | Regression für `local` / Env-Overrides |
| `scripts/loyal_gegenprobe.py` | Sechs Testfragen, Latenz und Pass/Fail-Bericht für Loyal 6GB |
| `tests_local_llm_start.py`, `tests_loyal_local_start.py`, `tests_loyal_gegenprobe.py` | Fehlerpfade der Startskripte / Gegenprobe |
