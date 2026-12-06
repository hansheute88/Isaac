# Browserless für Isaac — Design-Notiz

**Status:** Entwurf, kein Code. Kategorie **B (Infrastruktur)** nach `docs/SYSTEM_TAXONOMY.md` — kein Fortschritt der kognitiven Kernel-Fähigkeit (Kategorie A).

**Verdikt vorweg (§8):** Gegenüber dem bereits vorhandenen rootless Chromium-Fix bringt Browserless für Isaacs heutige Hosts kaum etwas. Empfehlung: nicht bauen, solange kein Host den Fix ausschließt.

**Entscheidungen des Owners (2026-12-04):** Zielumgebung *beides, lokal als Default* · Anwendungsfall *Screenshots/Scrape **und** interaktive Login-Sessions* · Umsetzung *erst Notiz*.

---

## 1. Zweck

Isaac soll Browser-Automation wahlweise **lokal** (heute: Playwright + Chromium-Binary) oder über **Browserless** als managed Browser fahren. Der Nutzen ist nicht „mehr Fähigkeit", sondern **weniger Runtime-Ballast**: `playwright install chromium` und die fehlenden System-Libs entfallen.

**Nicht Ziel:** Browser-Gates aufweichen, Free-Cloud-Schutz aushebeln, neue Autonomie, neue Tool-Oberfläche.

---

## 2. Ist-Stand (belegt)

| Stelle | Verhalten |
|---|---|
| `browser.py:437-455` | `_ensure_runtime()` startet lokal: `async_playwright()` → `self._browser = await self._pw.chromium.launch(headless=…, slow_mo=…, args=[--no-sandbox, …])` |
| `browser.py:~480-500` | `_create_instance()` legt **pro `KIInstance`** `self._browser.new_context(viewport, user_agent, …)` an → Isaacs Isolationsmodell |
| `browser.py:365` | Gate 1: `_browser_allowed()` prüft `cfg.browser_automation` **und** `cfg.browser_external_sites` |
| `browser.py:~377` | Gate 2: `_constitution_gate_browser()` — `outside_effect=True`, `risk=high`, Audit via `isaac_runtime_audit` |
| `config.py:535` | `_apply_free_cloud_runtime_guards()` erzwingt bei `free_cloud_enabled()`: `browser_automation = False`, `browser_external_sites = False` |
| `free_cloud.py` | Setzt zusätzlich `ISAAC_BROWSER_AUTOMATION=0`; `Dockerfile.free` nutzt `requirements-free.txt` **ohne** Playwright |
| `integrations/browserbase.py` + `tool_bridge.py:407` | Vorhandenes Muster: Adapter provisioniert nur eine Session per REST, **nicht** in `BrowserManager` verdrahtet |
| `tests_browser_live_playwright.py` | Vorhandenes Live-Test-Muster (opt-in Skip, wenn Runtime fehlt) |

---

## 3. Der Kernkonflikt: CDP-Modus vs. Playwright-nativ

Browserless bietet für bestehenden Playwright-Code zwei Wege (laut aktueller Doku, 2026-12 geprüft):

```python
# CDP — empfohlen von Browserless, Browserless-Helfer verfügbar
browser = await pw.chromium.connect_over_cdp("wss://production-sfo.browserless.io?token=…")

# Playwright-nativ — volle Playwright-Semantik, keine Browserless-Helfer
browser = await pw.chromium.connect("wss://production-sfo.browserless.io/chromium/playwright?token=…")
```

Isaac braucht **beides** (Owner-Entscheidung), also ist das keine Entweder-oder-Frage, sondern eine Fallunterscheidung:

| Isaac braucht … | CDP (`?token=`, `/chromium`) | Playwright-nativ (`/chromium/playwright`) |
|---|---|---|
| `new_context()` pro Instanz (Isolation) | **nein** — nur ein Default-Context (`contexts()[0]`) | ja |
| `page.route()` / `APIRequestContext` | nein | ja |
| Stealth, Ad-Blocking, Captcha-Solving, BQL | ja | nein |
| Authentifizierte Profile (`profile=…`) | ja | nein |
| Firefox / WebKit | nein (Chromium-only) | ja (`/firefox/playwright`, `/webkit/playwright`) |
| Verbindungs-Overhead | höher | niedriger |

**Konsequenz:** Der Satz „eine Zeile tauschen" stimmt für einzelne Seitenaufrufe, **nicht** für Isaacs Multi-Instanz-Modell. Wenn `new_context()` pro Instanz bleiben soll, gibt es zwei Wege:

- **A — eine Verbindung pro `KIInstance`:** jede Instanz bekommt eine eigene Browserless-Session. Isolation bleibt semantisch erhalten, kostet aber eine Session pro Instanz (Concurrency-Limit, Kosten, Latenz).
- **B — Default-Context teilen:** eine Session, `contexts()[0]`, pro Instanz nur `context.new_page()`. Billiger, aber die Cookie-/Storage-Isolation zwischen „KI-Instanzen" fällt weg.

Das ist die zentrale offene Design-Entscheidung — sie gehört nicht in den Code, bevor sie nicht bewusst getroffen ist.

---

## 4. Was unangetastet bleibt

- `cfg.browser_automation` / `cfg.browser_external_sites` als Gate 1 — Browserless ersetzt die Policy nicht.
- `_constitution_gate_browser()` als Gate 2 — jede Browserless-Session ist ein `outside_effect`, wird auditiert wie heute.
- `cfg.browser.headless` / `slowmo` behalten ihre Bedeutung (über Launch-Parameter bzw. Query-Parameter).
- Der lokale Pfad bleibt vollständig funktionsfähig; ein fehlender Token darf Isaac **nicht** lahmlegen, sondern fällt auf `local` zurück oder meldet ehrlich `ok=false`.

---

## 5. Der Free-Cloud-Guard — offene Entscheidung, keine Empfehlung

`config.py:535` setzt bei `free_cloud_enabled()` `browser_automation = False`. Das ist ein **Schutz gegen Chat-Hijack** auf dem öffentlichen Render-Free-Host, kein Versehen. `AGENTS.md` (2.0 §17, Regel 6) verbietet, Safety-Gates zu schwächen, um Fähigkeit zu demonstrieren.

Damit ist Browserless auf `isaac-free.onrender.com` **heute wirkungslos**. Drei Optionen, alle brauchen eine bewusste Owner-Entscheidung:

1. **Guard bleibt** — Browserless nur lokal/Termux und auf einem dedizierten Host. Kein Code-Risiko, kein Nutzen für die Free-Demo.
2. **Guard differenziert** — `browser_automation` bleibt aus, aber ein eng begrenzter, rein lesender Browserless-Pfad (nur Screenshot/Content auf Allowlist) wird separat erlaubt. Aufwendiger, braucht eigenen Audit-Pfad.
3. **Free-Cloud behält Browser aus** — und die Free-Demo bleibt bewusst browserlos.

---

## 6. Token-Handling

- Der Token gehört in `.env` bzw. `secrets_store`, **nicht** in Code, Commit oder Log.
- Browserless nimmt den Token laut Doku als `?token=`-Query-Parameter. Damit landet er in URLs — **Endpoints dürfen nicht geloggt werden** (auch nicht in Fehlermeldungen, `repr()` von `connect_kwargs()`, Tracebacks oder Dashboard-Panels).
- Ein Token, der in einem Chat, Ticket oder Log aufgetaucht ist, gilt als kompromittiert und wird im Dashboard rotiert.

---

## 7. Offene Punkte

1. **Tarif klären** — Shared Cloud (`production-sfo.browserless.io`) oder Dedicated/Private Fleet (`chrome.browserless.io`)? Ein Private-Fleet-Token gegen die Shared-Cloud ergibt 401 und sieht wie ein kaputter Key aus.
2. **§3 entscheiden** — Verbindung pro Instanz (Isolation, teurer) oder Default-Context (billiger, keine Isolation).
3. **§5 entscheiden** — bleibt Browser auf Free-Cloud aus?
4. **§8 zuerst lesen** — wenn das Verdikt trägt, sind 1–3 gegenstandslos.

---

## 8. Ehrliche Abwägung: Browserless vs. Chromium-Fix

**Die Frage verschiebt sich, weil der „reine Fix" schon existiert.** `run_isaac.sh:72-168` zieht die Debian-Pakete ohne root (`apt-get --download-only`), entpackt sie per `dpkg-deb -x` nach `runtime/syslibs`, setzt `LD_LIBRARY_PATH` und `FONTCONFIG_FILE` und prüft danach hart per `ldd`, ob etwas fehlt. Der letzte Commit auf `main` (`8e453e0`) ist genau dieser Fix. Die Alternative lautet also nicht „Fix vs. Browserless", sondern **„Browserless vs. ein bereits laufender rootless Chromium"**.

### Was der Fix kostet

- Entpackte Libs in `runtime/syslibs`, Größenordnung **rund 200 MB (Schätzung, nicht gemessen)** — nach jedem Restore neu zu ziehen, weil nicht archiviert.
- Debian-only: braucht `apt-get`, `dpkg-deb` und erreichbare Debian-Mirrors. Alpine und Termux laufen über separate Skripte (`install_alpine.sh`, `start_termux.sh`).
- Hängt am Basis-Image: auf distroless gibt es diesen Weg nicht.

### Wo der Fix greift — und wo nicht

| Umgebung | Fix greift? | Browserless nötig? |
|---|---|---|
| Lokal Windows | ja (`install_windows11.ps1`) | nein |
| Lokal Linux/macOS | ja | nein |
| VM/Container mit root | ja (`playwright install --with-deps`) | nein |
| Render **Free** (`Dockerfile.free`) | nicht relevant: das Image hat Playwright gar nicht, `free_cloud.py` setzt `ISAAC_BROWSER_AUTOMATION=0` | nein, Guard bleibt |
| Rootless Debian-Container | ja, aber mit Lib-Payload (geschätzt ~200 MB) | nur wenn Payload verboten ist |
| Alpine / distroless / kein Debian-Mirror | **nein** | **ja** — einziger echter Gewinn |
| Termux/Android | eigener Pfad; native Chrome wird ohnehin bevorzugt | nein |

### Was Browserless wirklich bringt

1. Rendering auf Hosts, auf denen kein Debian-Paket entpackt werden kann (distroless, Alpine, gesperrte Mirrors). Echter, aber schmaler Gewinn.
2. Kein Lib-Payload und kein Re-Download nach einem Restore. Operativer Gewinn.
3. Stealth, Captcha-Solving, authentifizierte Profile — nur im CDP-Modus, also nur ohne Context-Isolation. Fähigkeitsgewinn für fremde, feindliche Seiten.

### Was Browserless kostet

1. **Konflikt mit Isaacs Identität.** `AGENTS.md` beschreibt Isaac als lokal, datenschutzorientiert und lokal verankert. `browser.py` verwaltet `LoginProfile` und `_load_creds()`; im Login-Szenario — vom Owner ausdrücklich als Anforderung genannt — lägen Owner-Cookies und Zugangsdaten im Browser eines Drittanbieters. Das ist eine Datenschutz-Regression, kein Feature.
2. Neue externe Abhängigkeit, Secret, Session-Limits, Latenz pro Aktion (SFO) und Kosten.
3. Löst Free-Cloud nicht (der Guard bleibt) — genau dort sind die Libs überhaupt kein Problem.
4. Kategorie B in einer Phase, die „consolidate, not expand" sagt; `Dockerfile.free` kopiert `integrations/` derzeit nicht einmal mit.

### Verdikt

Für Isaacs heutige Use-Cases bringt Browserless **gegenüber dem bestehenden Fix kaum etwas**. Der Fix deckt lokal, VM/Container mit root und rootless Debian ab; Free-Cloud ist per Guard browserlos. Übrig bleibt genau ein Fall: ein Host, auf dem kein Debian-Paket entpackt werden darf. Ein solcher Host ist heute nicht identifiziert.

### Empfehlung, in dieser Reihenfolge

1. **Nichts bauen.** Beobachten, ob der rootless Pfad real scheitert — `data/apt-libs.log`, `data/chromium-ldd-*.txt`.
2. **Docker-Pfad härten**, falls gehostet werden soll: `playwright install --with-deps chromium` als eigener Layer. Ein Satz, root vorhanden, kein Runtime-Unpacking.
3. **Payload cachen**, falls die Restore-Kosten stören.
4. **Browserless nur ohne Owner-Login** und nur, wenn ein konkreter Host den Fix ausschließt — dann CDP-Modus, nie für `LoginProfile`.

Solange kein Host den Fix ausschließt, fällt die Abwägung gegen den Einbau aus.

---

## 9. Anhang: falls doch gebaut

Kurzfassung der Umsetzungsdetails — bewusst knapp, weil §8 gegen den Einbau spricht.

**Form**

1. Neues Modul `integrations/browserless.py` nach dem Muster von `integrations/browserbase.py`: `enabled`, `available()`, `status()`, `connect_kwargs()`. Kein vendor-spezifisches HTTP außerhalb dieses Moduls.
2. `browser.py::_ensure_runtime()` bekommt einen Backend-Zweig: `local` (Default, heutiger `chromium.launch()`-Pfad unverändert) oder `browserless` (`connect_over_cdp()` bzw. `connect()` je nach Modus).
3. `_create_instance()` bekommt die Fallunterscheidung aus §3 — Verbindung pro Instanz oder geteilter Default-Context.
4. `browser.close()` ist bei CDP ein *Disconnect*, kein Prozess-Kill; der Session-Lifecycle liegt beim Anbieter.

**Env:** `ISAAC_BROWSER_BACKEND` (`local` \| `browserless`, Default `local`) · `BROWSERLESS_TOKEN` (Secret, nie im Repo) · `ISAAC_BROWSERLESS_MODE` (`cdp` \| `playwright-native`) · `ISAAC_BROWSERLESS_REGION` (Default `production-sfo`) · `ISAAC_BROWSERLESS_TIMEOUT` (Default `30`).

**Risiken:** Latenz je Aktion (Region konfigurierbar) · Session-Limits bei Verbindung pro Instanz · `new_context()` stillschweigend wirkungslos → Test auf die Anzahl von `contexts()` · Token landet in URLs → nie loggen · Anbieterausfall → Fallback `local` mit ehrlichem `ok=false` · Session-Timeout → als Fehler melden, kein stiller Retry.

| Punkt | Wert |
|---|---|
| Aufwand | ~80–120 Zeilen plus zwei Tests (Schätzung) |
| Rückfallweg | `ISAAC_BROWSER_BACKEND` unset → exakt heutiges Verhalten, kein Codepfad aktiv |
| Unit-Test | `available()`-Matrix ohne Netz, `status()` ohne Secret — Muster `tests_integrations.py` |
| Live-Test | ein Lauf gegen example.com, opt-in per Env — Muster `tests_browser_live_playwright.py` |
| Regression | `py_compile`, `sanity_check.py`, die drei `unittest`-Module mit `ISAAC_DISABLE_VECTOR_MEMORY=1`; Validierungsfall F unverändert |
