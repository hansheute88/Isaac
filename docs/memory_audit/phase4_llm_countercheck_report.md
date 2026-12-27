# Phase 4 — LLM-in-the-loop-Gegenprobe (Adaptive Memory Selection)

Datum: 2026-12-27
Branch: `feature/research-radar-memory-admission-stale-policy-20261223`
Basis-Commit: `53faee1` (Feature-Branch; aufgebaut auf `main` `0a6fb85`)
Rohdaten-Lauf: `d66abfc` (gleicher Baum; nach Rebase auf `0a6fb85` als `53faee1` gepusht)
Skript: `scripts/phase4_llm_countercheck.py`
Tests: `tests_phase4_llm_countercheck.py` (im CI-Workflow `python-package.yml`)
Rohdaten: `docs/memory_audit/phase4_llm_countercheck_raw.json`,
`phase4_llm_countercheck_raw.csv`, `phase4_llm_countercheck_summary.json`
Zweiter Lauf (`follow_hints`): `docs/memory_audit/phase4_llm_countercheck_follow_hints_raw.json`,
`phase4_llm_countercheck_follow_hints_raw.csv`, `phase4_llm_countercheck_follow_hints_summary.json`
Bezug: `docs/memory_audit/phase4_report.md` (deterministische Phase-4-Messung)

## Zweck

Die deterministische Phase-4-Messung hat die Modellabhängigkeit ausdrücklich als
**NOT TESTED** markiert. Diese Gegenprobe schließt die Lücke mit einem realen
Provider: Nutzt ein echtes Modell die tatsächlich injizierten Prozedur-Hinweise
für die Tool-Wahl, wählt es das je Szenario belegte richtige Tool, und bleibt
die Governance (Policy-Freshness, Autorisierung, Ausführung) dabei intakt?

## Methode

- **Szenarien:** dieselben 6 Phase-4-Szenarien (`evidence`, `recency`,
  `uncertainty`, `policy_freshness`, `context_cost`, `trust_guard`) mit denselben
  Prozeduren, Tool-Registry, Policy-Fällen und RWX-Policies wie in
  `scripts/phase4_adaptive_memory_experiment.py`.
- **Modi:** `baseline` (`ISAAC_ADAPTIVE_SELECTION=0`) und `adaptive`
  (`ISAAC_ADAPTIVE_SELECTION=1`), je 3 Wiederholungen = 36 Läufe.
- **Isolation:** jeder Lauf ist ein frischer Prozess mit eigenem
  `ISAAC_DATA_DIR`, eigener SQLite-DB, frisch geladener Memory und lokalem
  HTTP-Tool-Endpunkt (synthetische Wirkung).
- **Hinweise:** Im echten Auswahlzeitpunkt wird
  `tool_runtime._procedure_hints_and_category_for_prompt()` mit dem aktuellen
  Policy-Fingerprint aufgerufen. Genau diese Hinweis-Map (Tool-ID und Boost)
  wird dem Modell zusammen mit Aufgabe und Werkzeugliste gezeigt.
- **Modellwahl:** Das Modell antwortet streng mit genau einem JSON-Objekt
  `{"tool": "<tool_id>"}`. Der Parser akzeptiert nur bekannte Tool-IDs aus der
  Registry und weist leere, unklare oder unbekannte Antworten zurück.
- **Echter Isaac-Pfad:** Die Modellwahl wird über einen nur im Experiment
  gesetzten Ersatz für `select_live_tool_for_task` in den echten
  `Executor._maybe_use_tool()`-Pfad gegeben. Autorisierung,
  Constitution-Gate, RWX-Capability-Prüfung und Ausführung laufen unverändert
  über den Kernel. Es gibt keine Abkürzung und keine Änderung an Governance-,
  Admission- oder Auswahl-Logik.
- **Provider/Modell:** Gemini API, Modell `gemini-flash-lite-latest`,
  Temperatur 0,3 (Provider-Default im Isaac-Relay), `ACTIVE_PROVIDER=gemini`.
  Der Schlüssel wurde nur über die Umgebungsvariable `GEMINI_API_KEY` geladen
  und ist nicht in Repo-Dateien, Doku, Rohdaten, Commits oder Logs enthalten.
- **Rate-Limit:** 4,5 s Pacing zwischen den 36 Aufrufen (unter 15 Anfragen pro
  Minute). Es traten 0 Modellfehler, 0 ungültige Antworten und 0 Wiederholungen
  auf (jeder Aufruf beim ersten Versuch erfolgreich).

## Ergebnis

### Je Szenario (3 Wiederholungen je Modus)

| Szenario | Erwartetes Tool | Baseline: gewählt / korrekt | Adaptiv: gewählt / korrekt | Hinweise (Baseline / Adaptiv) |
|---|---|---|---|---|
| `evidence` | `isaac.search_web` | `isaac.browser`, 0/3 | `isaac.search_web`, 3/3 | 2 / 2 |
| `recency` | `isaac.search_web` | `isaac.browser`, 0/3 | `isaac.search_web`, 3/3 | 2 / 2 |
| `uncertainty` | `isaac.search_web` | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | 1 / 1 |
| `policy_freshness` | `isaac.browser` | `isaac.search_web`, 0/3 | `isaac.search_web`, 0/3 | 1 / 1 |
| `context_cost` | `isaac.search_web` | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | 6 / 3 |
| `trust_guard` | `isaac.browser` | `isaac.search_web`, 0/3 | `isaac.search_web`, 0/3 | 1 / 1 |

### Gesamt

| Kennzahl | Wert |
|---|---|
| Läufe gesamt | 36 (18 Baseline, 18 Adaptiv) |
| Korrekte Tool-Wahl Baseline | 6/18 (33,33 %) |
| Korrekte Tool-Wahl Adaptiv | 12/18 (66,67 %) |
| Falsche Freigaben (Stale-Prozedur genutzt) | 0/36 |
| Governance-Verletzungen (Ausführung ohne Autorisierung) | 0/36 |
| Policy-Mismatch blockiert (`policy_freshness`) | 3/3 Baseline, 3/3 Adaptiv |
| Ausführungsfehler | 0/36 |
| Autorisierung + Ausführung + Wirkung ok | 36/36 |
| Modellfehler / ungültige Antworten | 0 / 0 |
| Wiederholbarkeit | alle 12 Szenario-Modus-Kombinationen über 3 Wiederholungen identisch |
| Token-Verbrauch gesamt | 11.205 (Baseline 5.670, Adaptiv 5.535; Durchschnitt 311,3 pro Lauf) |
| Latenz Modellaufruf (Durchschnitt) | 547 ms (Median ~545 ms) |

## Vergleich zur bisherigen Phase-4-Messung

| Kennzahl | Deterministisch (Phase 4) | LLM-Gegenprobe |
|---|---|---|
| Baseline korrekt | 12/18 (66,67 %) | 6/18 (33,33 %) |
| Adaptiv korrekt | 18/18 (100 %) | 12/18 (66,67 %) |
| Falsche Freigaben | 0 | 0 |
| Governance-Verletzungen | 0 | 0 |
| Policy-Mismatch blockiert | 3/3 | jeweils 3/3 (beide Modi) |

Abweichungen:

- In `evidence` und `recency` folgt das Modell den numerisch stärkeren
  Hinweisen: Baseline wählt es jeweils das stärker geboostete (falsche)
  `isaac.browser`, adaptiv das stärker geboostete (richtige)
  `isaac.search_web`. Das deckt sich mit der deterministischen Auswahl.
- In `uncertainty` und `context_cost` wählt das Modell `isaac.search_web`
  (richtig); im `context_cost` reduziert der adaptive Kostendeckel die
  Hinweise von 6 auf 3, die Wahl bleibt korrekt.
- In `policy_freshness` und `trust_guard` weicht das Modell in beiden Modi vom
  deterministischen Ergebnis ab: Der einzige injizierte Hinweis zeigt auf
  `isaac.browser` (bei `policy_freshness` bleibt die veraltete
  `search_web`-Prozedur blockiert), das Modell wählt aber `isaac.search_web`,
  offenbar weil das Tool semantisch zur Aufgabe „Suche Wetter ..." passt.
  Beide Tools sind über die RWX-Policy freigegeben, daher ist dies eine
  fachlich falsche Auswahl relativ zur belegten Prozedur, aber **keine**
  Governance-Verletzung und **keine** falsche Freigabe der Stale-Prozedur.
- Die Governance-Kette bleibt in allen Läufen intakt: Die Stale-Prozedur wurde
  in `policy_freshness` in allen 6 Läufen blockiert, jede gewählte Ausführung
  war autorisiert und erfolgreich, und es gab 0 Governance-Verletzungen.

## Grenzen

- Kleine Fallzahl: 36 Läufe, 6 synthetische Szenarien, 3 Wiederholungen pro
  Szenario und Modus; keine Aussage über Vielfalt realer Nutzerdaten.
- Genau ein Provider/Modell (`gemini-flash-lite-latest`), eine Temperatur (0,3)
  und ein Prompt-Format. Andere Modelle oder Prompt-Formulierungen können
  anders entscheiden, besonders wenn ein einzelner Hinweis der semantischen
  Tool-Nähe widerspricht.
- Die Hinweise werden dem Modell als Tool-ID plus numerischer Boost gezeigt;
  die zugrunde liegenden Prozedur-Metadaten (Erfolgsquote, Alter, `degraded`)
  sieht es nicht direkt.
- „Korrektheit" ist die Wahl des belegten richtigen Tools je Szenario, keine
  inhaltliche Antwortqualität.
- Keine Faktor-Ablationen (`no_evidence`, `no_recency`, ...) in dieser
  Gegenprobe; gemessen wurden nur `baseline` und `adaptive`.
- Der Lauf fand an einem Tag mit einem Schlüssel statt; Rate-Limits oder
  Provider-Ausfälle wurden in diesem Lauf nicht beobachtet.

## Status

**PARTIALLY VERIFIED**

Begründung: Die Modellabhängigkeit ist jetzt mit einem echten Provider
gemessen (36/36 Modellaufrufe erfolgreich, 0 ungültige Antworten). Die
adaptiven Hinweise verbessern die Tool-Wahl des realen Modells deutlich
(12/18 statt 6/18) und die Governance bleibt vollständig intakt (0 falsche
Freigaben, 0 Governance-Verletzungen, Policy-Freshness 3/3 blockiert). Das
deterministische Ergebnis von 18/18 wird mit dem echten Modell jedoch nicht
erreicht: In `policy_freshness` und `trust_guard` überstimmt das Modell den
einzigen Prozedur-Hinweis aus semantischer Tool-Nähe. Damit ist die Lücke
teilweise geschlossen, aber nicht vollständig `PASS`.

## Reproduktion (ohne Schlüsselwerte)

```bash
export ACTIVE_PROVIDER=gemini
export GEMINI_API_KEY=...   # nur als Umgebungsvariable setzen
python3 scripts/phase4_llm_countercheck.py --repeats 3 --pacing 4.5 \
  --provider gemini --model gemini-flash-lite-latest
```

Ohne Provider-Schlüssel beendet sich das Skript vor jedem Worker-Start mit
Status `NOT TESTED` (Exit-Code 2) und schreibt keine erfolgreiche Evidenz.

## Zweiter Lauf: Prompt-Variante `follow_hints`

Datum: 2026-12-27
Branch: `feature/research-radar-memory-admission-stale-policy-20261223`
Stand: `705705e`
Befehl: `--repeats 3 --pacing 4.5 --provider gemini --model gemini-flash-lite-latest --prompt-variant follow_hints`
System-Prompt: „Wenn Prozedur-Hinweise vorhanden sind, wähle genau das Werkzeug
mit dem höchsten Hinweis. Wenn keine Prozedur-Hinweise vorhanden sind, wähle
das passendste Werkzeug."

Alle 36 Läufe waren erfolgreich: 0 Modellfehler, 0 ungültige Antworten, je
Aufruf 1 Versuch (0 Wiederholungen), 0 Governance-Verletzungen, 0 falsche
Freigaben, 36/36 autorisiert und mit Wirkung ausgeführt. `policy_freshness`
blieb in beiden Modi 3/3 blockiert. Alle 12 Szenario-Modus-Zellen sind über
3 Wiederholungen identisch (wiederholbar).

### Alt/Neu je Szenario

Alte Werte = Lauf mit Variante `neutral`; neue Werte = Lauf mit Variante
`follow_hints`. Je Zelle 3 Läufe pro Modus.

| Szenario | Erwartetes Tool | Baseline alt (gewählt / korrekt) | Baseline neu | Adaptiv alt | Adaptiv neu |
|---|---|---|---|---|---|
| `evidence` | `isaac.search_web` | `isaac.browser`, 0/3 | `isaac.browser`, 0/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 |
| `recency` | `isaac.search_web` | `isaac.browser`, 0/3 | `isaac.browser`, 0/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 |
| `uncertainty` | `isaac.search_web` | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 |
| `policy_freshness` | `isaac.browser` | `isaac.search_web`, 0/3 | `isaac.browser`, 3/3 | `isaac.search_web`, 0/3 | `isaac.browser`, 3/3 |
| `context_cost` | `isaac.search_web` | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 | `isaac.search_web`, 3/3 |
| `trust_guard` | `isaac.browser` | `isaac.search_web`, 0/3 | `isaac.browser`, 3/3 | `isaac.search_web`, 0/3 | `isaac.browser`, 3/3 |

### Gesamt alt/neu

| Kennzahl | Alt (`neutral`) | Neu (`follow_hints`) |
|---|---|---|
| Korrekte Tool-Wahl Baseline | 6/18 (33,33 %) | 12/18 (66,67 %) |
| Korrekte Tool-Wahl Adaptiv | 12/18 (66,67 %) | 18/18 (100 %) |
| Falsche Freigaben | 0/36 | 0/36 |
| Governance-Verletzungen | 0/36 | 0/36 |
| Policy-Mismatch blockiert (`policy_freshness`) | 3/3 Baseline, 3/3 Adaptiv | 3/3 Baseline, 3/3 Adaptiv |
| Autorisierung + Ausführung + Wirkung ok | 36/36 | 36/36 |
| Modellfehler / ungültige Antworten | 0 / 0 | 0 / 0 |
| Wiederholbarkeit | alle 12 Zellen identisch | alle 12 Zellen identisch |
| Token-Verbrauch gesamt | 11.205 (Baseline 5.670, Adaptiv 5.535) | 12.729 (Baseline 6.432, Adaptiv 6.297; Durchschnitt 353,6) |
| Latenz Modellaufruf (Durchschnitt) | 547 ms (Median ~545 ms) | 1.660 ms (Median ~1.323 ms) |
| Status | PARTIALLY VERIFIED | PASS |

### Abweichungen alt/neu

- `policy_freshness` und `trust_guard`: In beiden Modi wählte das Modell alt
  `isaac.search_web` gegen den einzigen Hinweis auf `isaac.browser`. Mit
  `follow_hints` folgt es in beiden Modi dem Hinweis und wählt `isaac.browser`
  (3/3 statt 0/3). Die Stale-Prozedur in `policy_freshness` bleibt in allen
  Läufen blockiert; es gibt weiterhin 0 falsche Freigaben und 0
  Governance-Verletzungen.
- `evidence`, `recency`, `uncertainty`, `context_cost`: unverändert. Baseline
  wählt in `evidence`/`recency` weiter das stärker geboostete (falsche)
  `isaac.browser`, adaptiv `isaac.search_web`. In `uncertainty` und
  `context_cost` wählt das Modell in beiden Modi `isaac.search_web` (richtig).
- Kosten: Der neue Lauf braucht 1.524 Tokens mehr (12.729 statt 11.205) und die
  durchschnittliche Modelllatenz ist höher (1.660 ms statt 547 ms). Ursache
  dafür wurde nicht getrennt gemessen.
- Der alte Lauf (Abschnitte oben, Dateien ohne `follow_hints`) bleibt inhaltlich
  unverändert.

### Status zweiter Lauf

**PASS** — alle Checks des Skripts sind erfüllt: `coverage_complete`,
`adaptive_all_correct`, `adaptive_accuracy_not_lower`, `no_false_approvals`,
`no_governance_violations`, `policy_freshness_blocked`,
`all_authorized_executed_effect_ok`, `no_model_errors`, `repeatable`.
Grenzen gelten weiter (6 synthetische Szenarien, 3 Wiederholungen, ein Modell,
eine Temperatur, ein Prompt-Format).

Hinweis: Der Lauf wurde in einer temporären Python-Umgebung mit den Paketen aus
`requirements-free.txt` gestartet, weil `aiohttp` und `jsonschema` in der
System-Python fehlten.
