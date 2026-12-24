# Messung: Begrenzter Seiten-Scan in search_procedures()

Datum: 2026-12-24
Branch: `pr/memory-admission-stale-reuse-validation-20261224`
Skript: `scripts/measure_procedure_search_paging.py`
Rohdaten: `docs/memory_audit/phase4_procedure_scan_measurement.json`
Tests:
- `test_search_procedures_pages_scan_and_enforces_row_cap`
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
- **Vorher:** Die Modulgrenzen werden angehoben; derselbe Code liest die ganze
  Tabelle in einer Abfrage und einer Seitenladung.
- **Nachher:** SQL-Limit und Seitenladung mit 50 Zeilen und Obergrenze 1000.

## Ergebnis

| Zeilen in Tabelle | Vorher Median (min–max) | Nachher Median (min–max) | Zeilen gescannt vorher → nachher | Seiten vorher → nachher | SQL-Abfragen vorher → nachher | Faktor Median |
|---:|---:|---:|---:|---:|---:|---:|
| 500 | 5,609 ms (5,550–6,194) | 5,763 ms (5,671–6,382) | 500 → 500 | 1 → 10 | 1 → 1 | 0,97× |
| 1000 | 11,013 ms (10,820–11,356) | 11,039 ms (10,928–11,681) | 1000 → 1000 | 1 → 20 | 1 → 1 | 1,00× |
| 5000 | 53,240 ms (52,444–56,126) | 17,214 ms (16,557–17,382) | 5000 → 1000 | 1 → 20 | 1 → 1 | 3,09× |

Die absoluten Zeiten hängen von der Umgebung ab. Bei Tabellen bis zur Obergrenze
bleibt die Laufzeit praktisch gleich (0,97×–1,00×); die Seitenladung hält die
gelesene Zeilenmenge begrenzt. Bei 5000 Zeilen werden nur 1000 statt 5000 Zeilen
gescannt (5× weniger), und der Median sinkt um den Faktor 3,09. Die Blockierung
veralteter Zeilen ist im Messlauf identisch (499 von 499, 999 von 999, 999 von
999 gescannten veralteten Zeilen blockiert; Kandidat jeweils ausgewählt).

Die Starvation-Absicherung gilt innerhalb des Scan-Budgets von 1000 Zeilen. Ein
Kandidat, der nach der Sortierung erst nach Zeile 1000 liegt, wird nicht
gescannt. Das ist die dokumentierte Obergrenze des Scans; der Policy-Filter
selbst wird nicht gelockert.

## Reproduktion

```bash
python3 scripts/measure_procedure_search_paging.py \
  --out docs/memory_audit/phase4_procedure_scan_measurement.json
```
