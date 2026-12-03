# Isaacs Infrastruktur — Research-Digest Runde 4 (2026-12-03)

**Fokus dieser Runde:** Tool-Ausführung (Argument-Verträge vor dem Dispatch), plus Sichtung
weiterer OSS-Agent-Runtimes. Fortsetzung von Runde 1–3; kein Link aus diesen Runden wird
wiederverwendet. Jede Quelle unten wurde in dieser Session tatsächlich per `read_url`
geöffnet; das Datum ist das, was die Quelle selbst zeigt — relative Angaben bleiben relativ.

**Geprüfter Ansatz:** Argumente gegen das deklarierte `inputSchema` prüfen, **bevor**
irgendetwas ausgeführt oder verbunden wird → **umgesetzt** (Details unten).

---

## (a) Externe Open-Source-Projekte in Isaacs Richtung

### NousResearch/hermes-agent — MIT, angelegt 2025-07-22, 80 027 Commits
Link: https://github.com/NousResearch/hermes-agent
Datum: Repo-Erstellung 2025-07-22 (GitHub-Kopfzeile); kein Release-Datum auf der Seite.
Isaac-Relevanz: deckt fast alle Isaacs-Flächen in einem Prozess ab — TUI, Gateway zu
Telegram/Discord/Slack, eigenkuratierendes Gedächtnis mit periodischen Nudges,
**autonome Skill-Erzeugung nach komplexen Tasks**, FTS5-Session-Suche mit LLM-Zusammenfassung,
Honcho als Nutzermodell und Kompatibilität mit dem `agentskills.io`-Standard. Genau die
Skill-Schicht, die Isaac nur als `SKILL.md`-Dateien hat.
Bewertung: als Vorbild notiert, **nichts gebaut** — ein selbstverbessernder Skill-Loop ist
ein neuer Layer und laut `AGENTS.md` außerhalb des Scopes dieser Runde.

### Serjbory/langchain-tool-args-validation-middleware — OSS-Middleware
Link: https://github.com/Serjbory/langchain-tool-args-validation-middleware
Datum: kein Datum auf der Seite sichtbar (so vermerkt).
Isaac-Relevanz: prüft LLM-emittierte Tool-Argumente **vor** der Ausführung und **vor** einem
Human-in-the-loop-Schritt und schickt bei Verstoß Fehler-ToolMessages zurück, damit das
Modell sich korrigiert. Wichtiger Gegenpunkt: der Default ist **fail-open**
(`on_failure="pass"` gibt nach `max_retries` die invaliden Argumente weiter), hart wird es
nur mit `on_failure="raise"`. Isaac fährt den harten Pfad: kein Dispatch bei Verstoß.
Bewertung: Muster übernommen, Middleware-Konstrukt selbst **nicht** (Isaac hat keinen
LangChain-Graph; der Guard sitzt im bestehenden `invoke_mcp_tool`-Pfad).

---

## (b) Veröffentlichungen, Debatten, Foren

### Validate tool-call arguments before your agent executes them (DEV, 2026-11-01)
Link: https://dev.to/cryptomoneymakr/validate-tool-call-arguments-before-your-agent-executes-them-an-80-line-json-schema-check-for-mcp-3emb
Datum: 2026-11-01 (publishDate der Seite).
Isaac-Relevanz: nennt die MCP-Spec direkt — Server **MUST** „validate all tool inputs", und
falsche Eingaben sind ein Tool-Ausführungsfehler mit `isError: true`, damit das Modell es
sieht und erneut versuchen kann. Der gezeigte Validator deckt genau den Ausschnitt ab, den
Tool-Schemata nutzen (`type`, `enum`, `const`, Längen, `pattern`, numerische Grenzen,
`items`/`minItems`/`maxItems`/`uniqueItems`, `properties`/`required`/`additionalProperties`),
**ohne Koerzierung** und mit fail-closed bei unbekannten Typen. Diese Sorte Fehler ist real:
`"4096"` gegen `integer`, erfundene Parameter, umbenannte Parameter, `../../etc/passwd`.
Genau diese Prüfung fehlte Isaac (siehe Befund unten).

### Hermes-PR #93478: pre-tool-call required-argument validation (2026-08-24)
Link: https://github.com/NousResearch/hermes-agent/pull/93478
Datum: 2026-08-24 (GitHub-Kopfzeile, created).
Isaac-Relevanz: der teuerste Fehlerfall ist nicht der Absturz, sondern die Schleife — das
Modell rief `skill_manage create` **neunmal** ohne `content` auf (ein Versuch mit dem falschen
Key `file_content`), jeder Aufruf lief, scheiterte, und der eingebaute Loop-Detektor greift
erst bei neun Fehlschlägen desselben Tools und dann nur als Warnung. Blockieren **vor** dem
Dispatch bricht den Zyklus an der Wurzel, weil es keinen Fehlschlag und damit keinen Retry
gibt. Die Blockmeldung ist gleichzeitig der Reparaturhinweis.

### HN 48788599 „Better Models: Worse Tools" — Debatte, relativ „3 months ago"
Link: https://news.ycombinator.com/item?id=48788599
Datum: HN zeigt nur „3 months ago" (kein absolutes Datum auf der Seite); der verlinkte
Artikel liegt unter `lucumr.pocoo.org/2026/7/4/`.
Isaac-Relevanz: der Thread ist sich uneinig, ob gute Fehlermeldungen reichen oder ob man
den Aufruf reparieren soll — ein Kommentar will Fehler mit Anleitung ausgeben („so ruft man
das Tool richtig auf"), ein anderer will Felder still korrigieren und den Aufruf trotzdem
ausführen. Isaacs Entscheidung: **nicht** korrigieren, sondern mit Pfad und Grund ablehnen —
stille Korrektur würde Werte erfinden, die das Modell nicht gemeint hat.

### microsoft/agent-framework #7588: Argumente werden vor jeder Middleware geprüft (2026-08-09)
Link: https://github.com/microsoft/agent-framework/issues/7588
Datum: 2026-08-09 (GitHub-Kopfzeile).
Isaac-Relevanz: zeigt die Gegenfalle — wenn Validierung **vor** jedem Erweiterungspunkt
zuschlägt, gibt es keine Stelle mehr, an der ein Framework die Form reparieren kann; genannt
werden `files='["a", "b"]'` als JSON-String statt Liste und `{"item": [...]}`-Wrapping zweier
Ollama-Modelle. Für Isaac heißt das: die Fehlermeldung muss den Pfad und den erwarteten Typ
nennen (Reparatur ohne Seam), und der Guard darf nur greifen, wenn ein Schema deklariert ist.

### AWS Well-Architected, Agentic AI Lens — AGENTSEC02-BP02 „Validate tool inputs and outputs"
Link: https://docs.aws.amazon.com/de_de/wellarchitected/latest/agentic-ai-lens/agentsec02-bp02.html
Datum: kein Datum auf der Seite sichtbar (so vermerkt).
Isaac-Relevanz: begründet die Schicht, nicht nur das Prinzip — „Agents generate tool
parameters from model output, which means malformed or adversarial inputs can reach tools
through ordinary reasoning, not just through unauthorized callers." Empfiehlt JSON-Schema im
Invocation-Pipeline-Schritt (Typen, Wertebereiche, Längen, Formate) **bevor** Funktionslogik
läuft, plus `additionalProperties: false`. Deckt sich mit Isaacs Ort der Prüfung.

### aaif.io — Improving tool-call reliability with JSON Schema 2020-12
Link: https://aaif.io/blog/improving-tool-call-reliability-with-json-schema-2020-12
Datum: kein Datum im Artikel selbst sichtbar; der Suchindex nennt 2026-08-31 (so vermerkt).
Isaac-Relevanz: MCP 2026-07-28 hebt `inputSchema`/`outputSchema` auf JSON Schema 2020-12
(SEP-2106). Implementierungen können damit Argumente **vor** der Business-Logik ablehnen und
strukturiertes Feedback zum Reparieren geben. Für Isaacs Validator heißt das: der Ausschnitt
muss mit 2020-12-Schemata umgehen (Typ-Arrays, `enum`, `const`), nicht mit einem proprietären
Format.

---

## Was diese Runde **nicht** hergibt

- **Provider:** nichts Neues gefunden. Isaacs `relay.py:186` berechnet bereits einen Cooldown
  aus `consecutive_failures`, `relay.py:530/582/605/640/680/736` behandeln 429 je Backend,
  `key_health.py:144` markiert `BLOCKED, "rate limited (429)"`. Kein neuer Ansatz, der das
  schlägt — bewusst nichts gebaut.
- **Skills:** nichts Neues gefunden, das ohne neuen Layer auskäme. Hermes' selbstverbessernde
  Skills (oben) sind verlockend, aber ein Skill-Feedback-Loop ist ein eigener Layer; `AGENTS.md`
  schließt „broad persistence redesign" und neue Layer in dieser Runde aus.
- **MCP-Client:** nichts Neues — Dual-Era-Client läuft in PR #61, Tool-Metadaten-Pinning in
  PR #62. Beide sind erledigt und werden hier nicht angefasst.

---

## Befund gegen den Code (vor der Änderung)

- `tool_runtime.py:215-217` (main `b22614e`): im Remote-Zweig wurde
  `client.invoke_tool(tool_name, args)` direkt aufgerufen — keine Prüfung der Argumente.
- `grep -rn "inputSchema\|input_schema" tool_runtime.py tool_registry.py tool_policy.py` → **0 Treffer**.
  Das deklarierte Schema lag also in der Bridge (`tools[].inputSchema`), wurde aber nie gelesen.
- Die lokale Registry (`tool_registry.py`) führt überhaupt keine Schemata; deshalb greift der
  Guard nur dort, wo ein Server ein Schema deklariert (Remote-Bridge) und behauptet sonst nichts.

## Umgesetzt

- `tool_argument_guard.py` (neu): `validate_arguments()` prüft die Argumente mit `jsonschema`
  gegen das deklarierte Schema (Stand nach der Nachprüfung, siehe unten) — keine Koerzierung,
  unbekannte `type`-Werte werden abgelehnt. `declared_schema()`/`check_tool_call()` lesen das
  Schema aus der Bridge; ohne deklariertes Schema wird nichts geprüft und nichts blockiert.
- `tool_runtime.py:215-228`: der Guard läuft **vor** der Client-Erzeugung; bei Verstoß gibt es
  `error_result("invalid_tool_arguments: …")` mit `failures` in den Metadaten, und es wird
  weder verbunden noch ausgeführt. Gültige Aufrufe und Aufrufe ohne Schema laufen unverändert.
- Regressionstests: `TestToolArgumentGuard` in `tests_phase_a_stabilization.py` (Validator,
  Pfadbildung, fail-closed, Blockade ohne Client-Erzeugung, Dispatch bei gültigen Argumenten,
  kein Blockieren ohne Schema).

## Nachprüfung: Bibliothek statt selbst gepflegter Teilmenge

`jsonschema` stand nicht in `requirements.txt`, war aber über `chromadb` (1.5.9) transitiv da —
im CI-/Vollinstall vorhanden, in den Slim-Images (`requirements-free.txt`: `Dockerfile`,
`Dockerfile.free`, Windows-Installer) **nicht**. Deshalb steht es jetzt explizit in beiden
Requirements-Dateien, und der handgeschriebene Validator ist ersetzt, nicht ergänzt:

- `tool_argument_guard.py`: 193 → 51 Zeilen. `validate_arguments()` ruft nur noch
  `validator_for(schema)` (ehrt `$schema`, sonst neueste Draft), `check_schema()` (Meta-Schema)
  und `iter_errors()` auf; die Fehlertexte mit `json_path` kommen aus der Bibliothek. Eigener
  Typ-, Enum-, Grenzwert-, `items`- und Pfad-Code ist entfallen (inkl. `MAX_DEPTH`, `pattern`-Regex,
  `uniqueItems`, `const`, `exclusive*`).
- Gewinn: `oneOf`/`anyOf`/`$ref` und `patternProperties` werden jetzt geprüft, statt
  durchzulassen (das war Annahme 4).
- `check_tool_call()` liefert nur noch die Fehlerliste; das doppelte `checked`/`schema_found`-Paar
  ist weg, ohne deklariertes Schema bleibt die Liste leer.
- Fail closed bleibt: `check_schema()` lehnt ein Schema mit Tippfehler im `type` ab, und ein
  `$ref` auf ein fremdes Dokument ist nicht auflösbar (`Unresolvable`) → der Aufruf wird blockiert.
- `format` wird nicht erzwungen (kein `FormatChecker` übergeben).

## Offene Annahmen (gesetzt, nicht gemessen)

1. **Keine Koerzierung** ist eine Setzung: `"4096"` wird abgelehnt, nicht in `4096` gewandelt.
   Das ist bewusst (kein Erfinden von Werten), kostet aber einen Retry bei Modellen, die Zahlen
   als String senden — genau der Fall aus agent-framework #7588.
2. **Fail-closed bei unbekanntem `type`** ist ebenfalls Setzung: ein Tippfehler im Schema des
   Servers blockiert alle Aufrufe dieses Tools, statt alles durchzulassen.
3. Nicht gemessen ist, ob das Modell die Fehlermeldung tatsächlich zum Reparieren nutzt; die
   Meldung nennt Pfad und erwarteten Typ, mehr ist nicht belegt.
4. `format` wird nicht erzwungen (kein `FormatChecker`) und ein `$ref` auf fremde Dokumente ist
   nicht auflösbar — solche Schemata blockieren jetzt, statt durchzulassen (fail closed).

## Härtung: Regex-Budget gegen fremde Schemata (Nachtrag)

**Risiko.** Der Guard prüft Argumente gegen ein Schema, das der *fremde* Server liefert.
`jsonschema` wertet `pattern`/`patternProperties` mit `re.search` aus, und `re` kennt keine
Zeitgrenze: `^(a+)+$` gegen `"aaaa…!"` backtrackt exponentiell. Damit war das Schema selbst ein
Weg, genau den Guard zu blockieren, der die Argumente schützen soll — ein Server mit einem
solchen `pattern` hätte den Kernel beliebig lange angehalten, ohne dass ein Tool je lief.

**Entscheidung.** Kein selbst gebauter ReDoS-Filter (Heuristiken wie „kein verschachtelter
Quantor" treffen legitime Muster wie `(?:https?://)?` und sind kein Beweis), sondern ein hartes
Wall-Clock-Budget:

- `has_regex_keywords()` geht alle Schema-Positionen ab und meldet, ob überhaupt ein
  `pattern`/`patternProperties` ausgewertet würde (`default`/`examples`/`enum`/`const` werden
  nicht als Schema gelesen). **Ohne Regex** bleibt alles wie bisher: in-process, 0,9 ms.
- **Mit Regex** läuft `_validate()` in einem Kindprozess (`sys.executable -c`, Schema und Wert
  als JSON über stdin/stdout) unter `subprocess.run(timeout=…)`. Bei Ablauf wird der Prozess
  beendet und der Aufruf endet fail closed:
  `$: schema not checkable: pattern check exceeded 1.5s budget`.
- Kindprozess statt Thread oder `fork`: `re` läuft GIL-gebunden in C, ein Thread kann die
  Schleife also nicht unterbrechen; `fork` aus einem Prozess mit Event-Loop-Threads ist
  deadlock-anfällig; `sys.executable -c` startet einen frischen Interpreter ohne die
  Main-Modul-Nebenwirkungen eines `multiprocessing`-`spawn`.
- `ISAAC_TOOL_GUARD_PATTERN_BUDGET` überschreibt das Budget — nur für Tests gedacht.
- `tool_runtime.py` ruft den Guard über `asyncio.to_thread` und nicht mehr direkt im
  Event-Loop: sonst würde ein Schema am Budget den Kernel bis zu 1,5 s lang anhalten
  (Dashboard/WS eingefroren), was derselbe Denial-of-Service in kleiner Form wäre.

**Tests** (`TestToolArgumentGuard`, jetzt 12):

- `test_expensive_pattern_is_cut_off_instead_of_hanging`: Schema mit `^(a+)+$`, Argument
  `"a" * 40 + "!"`, Budget 0,5 s → genau eine Meldung `$: schema not checkable: … budget`,
  Laufzeit < 5 s. Vor der Härtung lief dieser Fall praktisch unendlich.
- `test_schemas_without_regex_are_checked_in_process`: ohne `pattern` wird
  `_validate_supervised` nie gerufen (im Test auf `AssertionError` gepatcht).
- Guard-Klasse: 12 Tests in 3,6 s; CI-Testauswahl 320 Tests OK; flake8 (CI-Auswahl) 0;
  `evals.eval_runner` 231/231 (Hintergrundlauf, bekannte Playwright-/Shutdown-Meldungen).

**Grenzen (gemessen, nicht behauptet):**

- Kosten: Schema **mit** Regex **375 ms** pro Aufruf (Interpreter-Start + `jsonschema`-Import),
  ohne Regex **0,9 ms**. Der Guard läuft nur im Remote-MCP-Zweig; ein warmgehaltener
  Kindprozess oder ein Admission-Cache pro Schema wäre die nächste Stufe.
- Das Budget begrenzt eine Blockade auf ~1,5 s **pro Aufruf**; ein bösartiger Server kann jeden
  Aufruf weiterhin 1,5 s bremsen. Dagegen hilft Throttling, nicht dieses Budget.
- Lässt sich kein Kindprozess starten (z. B. eingefrorene EXE, in der `sys.executable -c`
  nicht funktioniert), blockiert der Aufruf fail closed statt ungeprüft durchzulaufen.
