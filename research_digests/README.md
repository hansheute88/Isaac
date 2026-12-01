# Research Digests

Maschinell erzeugte Markdown-Digests von `scripts/research_watch.py`.

- **Kadenz:** `.github/workflows/research-watch.yml` läuft alle 30 Minuten und
  schreibt auf den Branch `research-watch` (nie auf `main`).
- **Lokal:** `python3 scripts/research_watch.py --once` (oder `--loop`).
- **Dedupe:** Jeder Eintrag trägt `<!-- id:<source>:<id> -->`; der nächste Lauf
  liest diese Marker und meldet nur Neues.
- **Keine Bewertung:** Titel und Quellen sind Rohmaterial. Übernahme in Isaacs
  Faktenspeicher erfordert Prüfung, Quelle und Konfidenz.
- `latest.json` enthält den letzten Lauf für maschinelle Weiterverarbeitung.
- `deep-analysis-YYYY-MM-DD.md` sind **manuelle** Tiefenanalysen (Agenten-Turn):
  dieselben Projekte, aber bewertet gegen die Einzigartigkeits-/Übernahmefrage.
  Der Harvester sammelt, die Analyse urteil — beides nicht verwechseln.
- `deep-analysis-YYYY-MM-DD-roundN.md` sind **Folgerunden** mit neuen Suchfeldern.
  Jede Runde muss Projekte der Vorrunde ausschließen; unvermeidbare Duplikate
  werden in der Zeile als solche gekennzeichnet.
