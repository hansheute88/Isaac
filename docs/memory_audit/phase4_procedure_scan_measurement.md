# Messung: Begrenzter Seiten-Scan in search_procedures()

Datum: 2026-12-24
Branch: `pr/memory-admission-stale-reuse-validation-20261224`
Skript: `scripts/measure_procedure_search_paging.py`
Rohdaten: `docs/memory_audit/phase4_procedure_scan_measurement.json`
Tests:
- `test_search_procedures_more_than_1000_rows_scans_capped_pages_and_keeps_policy_gate`
- `test_search_procedures_paged_scan_keeps_policy_filter_and_finds_later_page_candidate`
- unverändert: `test_stale_procedure_rows_cannot_starve_current_candidate`,
  `test_policy_filter_does_not_let_stale_rows_starve_current_results`

## Umsetzung

- `PROCEDURE_SEARCH_PAGE_SIZE = 50`, `PROCEDURE_SEARCH_MAX_SCAN_ROWS = 1000`.
- Die SQL-Abfrage ist auf `PROCEDURE_SEARCH_MAX_SCAN_ROWS` Zeilen begrenzt.
- Zeilen werden mit `fetchmany(PROCEDURE_SEARCH_PAGE_SIZE)` seitenweise gelesen;
  nach der Obergrenze endet der Scan.
- Der Policy-Filter bleibt unverändert: Jede gescannte Zeile wird weiterhin pro
  Zeile gegen den aktuellen Policy-Fingerprint geprüft.
- Die Starvation-Tests bleiben unverändert und grün.

## Methodik

- Isolierte temporäre `DATA_DIR` und SQLite-Datenbank, keine produktiven Daten,
  keine Provider.
- Je Tabellengröße eine aktuelle Kandidatenzeile mit höchster Reliabilität und
  `rows - 1` veraltete Zeilen mit Policy-Fingerprint `POLICY-OLD`.
- Je Messpunkt 1 Aufwärmlauf und 5 Wiederholungen; jede Suche prüft, dass der
  Kandidat ausgewählt und jede gescannte veraltete Zeile blockiert wird.
- **Vorher:** Der alte unbegrenzte Abfragepfad über einen Verbindungs-Proxy:
  `SELECT * FROM task_procedures ORDER BY reliability DESC, ts DESC` mit
  `fetchall()` in einer Abfrage. Die Policy-Prüfung pro Zeile bleibt gleich.
- **Nachher:** SQL-Limit 1000 und Seitenladung mit 50 Zeilen.
- Das Zeitverhältnis ist `Median vorher / Median nachher`; ein Wert über 1
  bedeutet, dass die Nachher-Variante schneller ist.

## Ergebnis

| Zeilen in Tabelle | Vorher Median (min–max) | Nachher Median (min–max) | Zeilen gescannt vorher → nachher | Seiten vorher → nachher | SQL-Abfragen vorher → nachher | Zeitverhältnis vorher/nachher |
|---:|---:|---:|---:|---:|---:|---:|
| 500 | 9,277 ms (8,922–12,734) | 9,860 ms (9,566–16,038) | 500 → 500 | 1 → 10 | 1 → 1 | 0,94× |
| 1000 | 17,117 ms (16,369–17,357) | 18,540 ms (17,734–18,994) | 1000 → 1000 | 1 → 20 | 1 → 1 | 0,92× |
| 5000 | 80,842 ms (78,457–82,608) | 27,111 ms (27,086–27,208) | 5000 → 1000 | 1 → 20 | 1 → 1 | 2,98× |
| 10000 | 168,292 ms (164,810–177,356) | 41,032 ms (40,117–41,351) | 10000 → 1000 | 1 → 20 | 1 → 1 | 4,10× |
| 50000 | 831,229 ms (822,168–835,446) | 131,235 ms (130,825–133,525) | 50000 → 1000 | 1 → 20 | 1 → 1 | 6,33× |

Die absoluten Zeiten hängen von der Umgebung ab. Bei 500 und 1000 Zeilen bleibt
die Laufzeit praktisch gleich (0,92×–0,94×); die Seitenladung bringt dort keinen
Vorteil. Bei 5000 bis 50000 Zeilen werden nur 1000 statt 5000 bis 50000 Zeilen
gescannt (5× bis 50× weniger), und der Median sinkt um das Zeitverhältnis 2,98×
bis 6,33×. Alle gescannten veralteten Zeilen wurden blockiert: Bei 5000 Zeilen
sank die Zahl blockierter veralteter Zeilen von 4999 auf 999, bei 10000 von 9999
auf 999 und bei 50000 von 49999 auf 999. Bei 500 und 1000 Zeilen blieb sie gleich
(499 bzw. 999). Der Kandidat wurde jeweils ausgewählt.

Die SQL-Sortierung (`ORDER BY ... LIMIT`) liest weiterhin die Tabelle. Deshalb
steigt die Nachher-Zeit mit der Tabellengröße (27,1 ms bei 5000 Zeilen bis
131,2 ms bei 50000 Zeilen), obwohl nur 1000 Zeilen verarbeitet werden. Der
Gewinn kommt aus der Begrenzung von Laden und Policy-Prüfung.

## Relevanz der Obergrenze von 1000 Zeilen

Die Obergrenze von 1000 Zeilen wird ab einer Tabellengröße von mehr als 1000
Zeilen relevant, also ab 1001 Zeilen. Bei 500 und 1000 Zeilen entspricht der
begrenzte Scan der ganzen Tabelle; Vorher und Nachher sind praktisch gleich
(0,92×–0,94×). Ab 1001 Zeilen liest `search_procedures()` höchstens 1000 Zeilen
in 20 Seiten. Die gescannte Zeilenzahl bleibt dann konstant bei 1000, während die
Zeilenzahl in der Tabelle und damit die eingesparte Arbeit weiter wachsen.

Die Starvation-Absicherung gilt innerhalb des Scan-Budgets von 1000 Zeilen. Ein
Kandidat, der nach der Sortierung erst nach Zeile 1000 liegt, wird nicht
gescannt. Das ist die dokumentierte Obergrenze des Scans; der Policy-Filter
selbst wird nicht gelockert.

## Reproduktion

```bash
python3 scripts/measure_procedure_search_paging.py \
  --out docs/memory_audit/phase4_procedure_scan_measurement.json
```
