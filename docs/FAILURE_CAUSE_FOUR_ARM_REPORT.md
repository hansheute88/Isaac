# Failure-Cause Vier-Arm-Experiment — Kurzbericht

Stand: 2027-01-01 · Branch `feature/commit-gate-failure-cause-hygiene-20270101`

## Frage

Nutzt die Prozedurauswahl die gespeicherte Fehlerursache (`last_failure_cause`)
wirklich, oder verhält sie sich wie ein reines „failed“-Signal?

## Aufbau

- Skript: [`scripts/failure_cause_four_arm_experiment.py`](../scripts/failure_cause_four_arm_experiment.py)
- Baut auf `phase3_memory_learning_experiment.py` auf (isolierter Worker-Prozess
  pro Arm, eigenes `ISAAC_DATA_DIR`, deterministisches Test-Doppel, keine
  Provider-Keys).
- **20 Seeds** (1–20), **12 Tasks pro Seed** → **240 Tasks pro Arm**.
- Gleiche Tasks, gleiche Seeds und derselbe Outcome-Zufallsstrom pro Task über
  alle Arme. Nur Arm A nutzt zusätzlich einen separaten Selektions-RNG für die
  gleichverteilte Zufallsauswahl.
- 5 Kandidaten-Prozeduren mit gleicher Relevanz, unterschiedlicher
  Reliabilität (0,88 · 0,84 · 0,80 · 0,72 · 0,60) und wahrer Fehlerursache
  (`timeout`, `not_found`, `network`, `permission`, `unknown`). Maximal 4
  Versuche pro Task.
- Arme:
  - **A** kein Lernen: keine gespeicherten Fehler-Gewichte, Auswahl gleichverteilt zufällig über die 5 Kandidaten.
  - **B** opaque: gespeichert wird nur „failed“, keine Ursache → `unknown`/0,75.
  - **C** wahre Ursache: gespeichert wird die reale Ursache.
  - **D** vertauschte Ursache: Derangement als Kontrolle.

### Vorab festgelegte Metriken

1. **Erfolgsquote**: Anteil Tasks, die innerhalb von 4 Versuchen gelingen.
2. **Versuche pro Task**: mittlere Anzahl Versuche (auch fehlgeschlagene Tasks zählen mit 4).
3. **Reliabilität der gewählten Prozeduren**: Mittel der gespeicherten `reliability` über die gewählte Prozedur je Task.

## Ergebnis (20 Seeds, 240 Tasks je Arm)

| Arm | Bedingung | Erfolgsquote | Versuche/Task | Versuche bis Erfolg | Ø Reliabilität gewählt | Häufigste Erstwahl |
|-----|-----------|--------------|---------------|---------------------|------------------------|--------------------|
| A | kein Lernen (uniform) | 209/240 = **0,8708** | **2,0542** | 1,7656 | 0,7648 | gestreut (network 55, unknown 52, not_found 45, timeout 45, permission 43) |
| B | opaque (`unknown`) | 155/240 = **0,6458** | **2,8167** | 2,1677 | 0,8800 | timeout (240/240) |
| C | wahre Ursache | 239/240 = **0,9958** | **1,4042** | 1,3933 | 0,6000 | unknown (240/240) |
| D | vertauschte Ursache | 155/240 = **0,6458** | **2,8167** | 2,1677 | 0,8800 | timeout (240/240) |

- Laufzeit: **5,6 s** (Gesamtlauf inkl. 4 Worker-Subprozesse), hier auf der Cloud-VM.
- Reproduktion: `ISAAC_DISABLE_VECTOR_MEMORY=1 python3 scripts/failure_cause_four_arm_experiment.py --seeds 20`
- Rohdaten: `docs/memory_audit/failure_cause_four_arm_raw.json` / `.csv`,
  Zusammenfassung: `docs/memory_audit/failure_cause_four_arm_summary.json`.
- Alle Struktur- und Erwartungs-Checks im Lauf: `true`.

## Interpretation

- **C > B** klar bestätigt: 0,9958 vs. 0,6458 Erfolgsquote, 1,40 vs. 2,82
  Versuche/Task. Die Auswahl liest die wahre Ursache und weicht der Prozedur
  mit schwacher Ursache aus.
- **B ≥ D** gilt nur als **Gleichstand** (0,6458 = 0,6458, 2,8167 = 2,8167).
  In diesem Aufbau wählt D durch die Vertauschung ebenfalls die
  `timeout`-Prozedur (Label `unknown` hat das höchste Gewicht 0,75 und die
  höchste Reliabilität 0,88), also dieselbe schwache Prozedur wie B. Der
  D-Kontrollarm trennt hier nicht unabhängig von B.
- **A (kein Lernen)** liegt mit 0,8708 zwischen C und B: gleichverteilte
  Auswahl trifft im Mittel bessere Prozeduren als die opaque-Auswahl, die
  wegen der höchsten Reliabilität systematisch an der schwächsten Prozedur
  hängt.
- Ehrliche Einschätzung zur **Opaque-Messbarkeit**: Unter diesem synthetischen
  Aufbau ist der Unterschied opaque vs. wahre Ursache deutlich messbar
  (0,35 Erfolgsquote Differenz). Er entsteht aber nur, weil (a) Reliabilität
  und Ursachenschwere absichtlich gegenläufig sind und (b) die
  Erfolgswahrscheinlichkeit im Test-Doppel direkt an die wahre Ursache
  gekoppelt ist. In echten Daten wäre zuerst zu prüfen, ob gespeicherte
  Reliabilität und Ursache überhaupt entkoppelt sind; sonst kann „opaque“ allein
  durch Reliabilität ähnlich gut oder schlecht abschneiden. Die Aussage ist
  daher ein **Mechanik-Nachweis** (Auswahl reagiert auf das Ursachenfeld), kein
  empirischer Wirksamkeitsnachweis im Produktivbetrieb.

## Einschränkungen

- Deterministisches Test-Doppel, keine echte Tool-Ausführung, kein LLM, keine
  Provider-Keys; Modellabhängigkeit nicht getestet.
- Prozedurzustand bleibt während der Versuche eines Seeds statisch (keine
  Online-Aktualisierung von Reliabilität/Zählern zwischen Versuchen).
- Erfolgswahrscheinlichkeiten (`ENV_SUCCESS_PROB`) sind synthetisch gesetzt
  und nur ordnungsgleich zu `FAILURE_CAUSE_WEIGHTS`, nicht identisch.
- Nur 5 Kandidaten, ein Prompt, 12 Tasks × 20 Seeds; keine Generalisierung auf
  andere Aufgabenklassen.
- D ist in diesem Setup nicht unabhängig von B (siehe oben).
