# Research Watch (30 Minuten)

**Stand:** 2026-12-04 · Runner: `scripts/research_watch.py` · Digests: `research_digests/`

Isaacs Recherche-Auftrag: laufend neue Papers, Preprints, Foren-Threads und
Open-Source-Projekte zu den Isaac-Themen finden — ohne LLM-Kosten pro Lauf und
ohne ungebundene Hintergrund-Autonomie im Kernel.

---

## 1. Was automatisch läuft (nach Aktivierung)

| Ort | Verhalten | Voraussetzung |
|-----|-----------|---------------|
| GitHub Actions | `.github/workflows/research-watch.yml`, Cron `*/30 * * * *` | **einmalig aktivieren** (Abschnitt 2) |
| Branch | `research-watch` (nie `main`) | erster Push legt ihn an |
| Commit | nur bei neuen Items oder Quellenfehlern | — |
| Lokal | `scripts/install_research_watch_scheduler.sh` | **einmalig installieren** (Abschnitt 4) |

Ablauf im Workflow (bewusst in dieser Reihenfolge):

1. `actions/checkout` hält den Code der Workflow-Revision.
2. `RESEARCH_WATCH_WORKTREE` zeigt auf ein separates Verzeichnis.
3. `bash scripts/publish_research_watch.sh --prepare` legt dort den Digest-Branch
   an oder aktualisiert ihn ausschließlich per Fast-forward. Der Code-Checkout
   und sein Index bleiben unverändert.
4. `python3 scripts/research_watch.py --once --out "$RESEARCH_WATCH_WORKTREE/research_digests"`
   führt den aktuellen Collector gegen die bisherigen Digest-Marker aus.
5. `bash scripts/publish_research_watch.sh --publish` committet und pusht aus
   dem separaten Arbeitsverzeichnis. Code aus dem Digest-Branch wird nicht ausgeführt.

**Push/PR ist weich:** fehlt Remote, Token, Schreibrecht oder Netz, bleibt der
Commit lokal, es gibt eine klare Warnung und **Exit 0** — keine Meldung
„veröffentlicht". Ein erneutes `--prepare` erhält unveröffentlichte Commits;
`--publish` versucht den Push auch ohne neue Items erneut. Nach fehlgeschlagenem
Push wird kein PR-Schritt gestartet. Auf kurzlebigen CI-Runnern hält das
Workflow-Artefakt die Digest-Dateien sieben Tage für manuelle Wiederherstellung vor.

**Konflikte sind hart:** Bei divergierender lokaler/entfernter Historie bricht
`--prepare` ab und erhält beide Stände. Bei fremden vorgemerkten Dateien im
Digest-Arbeitsverzeichnis bricht `--publish` vor dem Staging ab. Der Caller muss
diese Konflikte gezielt auflösen; es gibt kein Reset und keinen Force-Push.

**Branch-Guard ist hart:** `main` und `master` (auch als `origin/main`,
`refs/heads/main`, …) werden von `publish_research_watch.sh` in `--prepare` und
`--publish` mit **Exit 1** verweigert, bevor irgendetwas ausgecheckt, committet
oder gepusht wird. Der Guard hängt nicht an einer Env-Variable, sondern am
Branch-Namen: `RESEARCH_WATCH_BRANCH=main` kann einen Lauf nicht auf den
Integrationsbranch umlenken.

---

## 2. Einmalige Nutzer-Aktivierung (nur du kannst das)

1. **Workflow auf den Default-Branch bringen.** GitHub plant `schedule` nur für
   Workflows, die auf dem Default-Branch liegen.
2. **Actions aktivieren:** Repo → Settings → Actions → General →
   „Allow all actions and reusable workflows".
3. **Workflow-Rechte:** Settings → Actions → General → Workflow permissions →
   „Read and write permissions" (das YAML setzt `contents: write` und
   `pull-requests: write`, eine Org-Policy kann beides aber überschreiben).
4. Optional PR-Modus: im Workflow `RESEARCH_WATCH_OPEN_PR=1` setzen. Das YAML
   fordert dafür `pull-requests: write` an, deshalb genügt `GITHUB_TOKEN`; ein
   eigenes Repository-Secret `GH_TOKEN` (repo-Scope) ist nur nötig, wenn eine
   Org-Policy die Workflow-Rechte beschneidet. Ohne Token wird der PR-Schritt
   sauber übersprungen; Standard ist **aus**.
5. Optional Semantic Scholar: Secret `S2_API_KEY` (ohne Key fast immer 429).

**Ehrliche Grenzen von GitHub Actions:**

- Schedules sind UTC und können unter Last um ~5–15 Minuten verzögert sein.
- GitHub deaktiviert `schedule` nach **60 Tagen Repo-Inaktivität**; eine
  manuelle Auslösung oder ein Commit reaktiviert ihn.
- `GITHUB_TOKEN`-Pushes auf geschützte Branches können abgelehnt werden →
  weicher Fehler, Digests bleiben lokal im Runner-Lauf.

---

## 3. Verifikation ohne echtes Repo (Scratch-Beweis)

```bash
bash scripts/verify_research_watch.sh
```

Das Skript baut ein Wegwerf-Repo mit Bare-Remote, kopiert Workflow + Skripte,
führt die Workflow-Kommandos wirklich aus und prüft unter anderem:

| Fall | Beweis |
|------|--------|
| frischer Lauf | genau **1** Commit **ahead of main** auf `research-watch`, enthält Digest **und** `state.json`; `main` SHA + Count unverändert |
| zweiter Lauf ohne Neuigkeiten | **0** Commits, Digest-Checksum unverändert, `latest.json`/`state.json` nicht neu geschrieben, Working Tree clean |
| gemischter Feed (alt + neu) | nur das neue Item wird gemeldet; alter Marker bleibt **einmal** |
| Remote fehlt | Exit **0**, Meldung „NOT published", Bare-Remote unverändert, lokaler Commit bleibt |
| Token fehlt (PR) | Exit **0**, „PR skipped", Push der aufgelaufenen Commits funktioniert |
| geschützter Branch | `main`, `master`, `origin/main`, `refs/heads/main` → Exit **1** für `--prepare` **und** `--publish`, kein Commit, `main` SHA und Bare-Remote unverändert, Code-Checkout bleibt auf `main` |
| Push-Wiederholung | unveröffentlichter Commit bleibt nach `--prepare` erhalten und wird ohne neue Items gepusht |
| Code-Provenienz | neuer Collector vom Code-Checkout läuft gegen einen Digest-Branch mit älterem Collector |
| Index-Isolation | vorgemerkte Änderungen des Code-Checkouts bleiben unverändert; fremde Änderungen im Digest-Index werden abgewiesen |
| Historie | frischer Checkout dedupliziert alte Digests; Fast-forward bei Remote-Fortschritt; beide Stände bleiben bei Divergenz erhalten |
| Workflow-Rechte | die kopierte `.github/workflows/research-watch.yml` enthält `contents: write` **und** `pull-requests: write` (Basis für `RESEARCH_WATCH_OPEN_PR=1` mit `GITHUB_TOKEN`) |

Das echte Repo und seine Remotes werden nicht angefasst (Temp-Verzeichnis,
`trap` räumt auf).

Deterministische Einzelläufe ohne Netz (auch für CI):

```bash
python3 scripts/research_watch.py --once --fixtures fixtures.json --out /tmp/rw
```

Fixture-Form: Liste von Items oder `{"arxiv": [...], "hackernews": [...]}` mit
`source`, `id`, `title`, `url` (optional `published`, `summary`, `meta`).

---

## 4. Pfad ohne GitHub (lokal, cron oder systemd)

Exakte Befehlsfolge aus dem Repo-Root (einmal real ausgeführt am 2026-11-30):

```bash
cd /pfad/zu/Isaac
mkdir -p data
.venv/bin/python scripts/research_watch.py --once          # oder: python3 …
ls -la research_digests/                                   # digest-YYYY-MM-DD.md + state.json
```

### cron

```bash
bash scripts/install_research_watch_scheduler.sh --cron --print
bash scripts/install_research_watch_scheduler.sh --cron --install
# installiert genau eine Zeile:
# */30 * * * * cd '<repo>' && '<python>' scripts/research_watch.py --once >> '<repo>/data/research_watch.log' 2>&1
```

Der Installer ist idempotent (kein doppelter Eintrag) und ändert sonst nichts.
Fehlt auf dem Host `crontab`, bricht `--cron --install` **vor** dem Aufruf ab und
nennt den `--loop`-Fallback (`scripts/research_watch.py --loop --interval 1800`)
statt eines rohen `crontab: command not found`.

### systemd (User-Timer, kein root)

```bash
bash scripts/install_research_watch_scheduler.sh --systemd --print
bash scripts/install_research_watch_scheduler.sh --systemd --install
systemctl --user list-timers isaac-research-watch.timer
journalctl --user -u isaac-research-watch.service -n 50
```

Timer: `OnCalendar=*:0/30`, `Persistent=true` (holt einen verpassten Lauf nach),
`RandomizedDelaySec=120`. `--print` zeigt die Units, ohne etwas zu schreiben.

Der lokale Collector und Scheduler schreiben weiterhin ohne Git in das
angegebene Ausgabeverzeichnis. Für den Publisher muss der Collector ausdrücklich
das separate Digest-Verzeichnis verwenden:

```bash
export RESEARCH_WATCH_WORKTREE="$(pwd)/../isaac-research-digests"
bash scripts/publish_research_watch.sh --prepare
python3 scripts/research_watch.py --once --out "$RESEARCH_WATCH_WORKTREE/research_digests"
RESEARCH_WATCH_PUSH=0 bash scripts/publish_research_watch.sh --publish
```

Ohne `RESEARCH_WATCH_WORKTREE` nutzt der Publisher
`<git-common-dir>/research-watch-worktree`. `RESEARCH_WATCH_DIR` benennt nur
das relative Datenverzeichnis darin (Default `research_digests`); derselbe Pfad
muss als `--out` an den Collector gehen. Bereits im Code-Checkout vorhandene
Digests werden nicht automatisch kopiert. Für Veröffentlichung `RESEARCH_WATCH_PUSH=0`
weglassen; ohne Remote bleibt der Commit lokal.

---

## 5. Quellen

| Quelle | Endpoint | Standard | Hinweis |
|--------|----------|----------|---------|
| arXiv | `export.arxiv.org/api/query` | ✅ | 1 Request/Thema, `all:"<phrase>"` |
| OpenAlex | `api.openalex.org/works` | ✅ | `from_publication_date` + `title_and_abstract.search`, sortiert nach Datum |
| Hacker News | `hn.algolia.com/api/v1/search` | ✅ | Debatten, Tool-Releases |
| Lobsters | `lobste.rs/newest.json` | ✅ | kein Key; keine JSON-Suche vorhanden (404), daher Feed einmal pro Lauf + lokaler Themenfilter. Link = Diskussion, Artikel in `meta.article_url` |
| GitHub | `api.github.com/search/repositories` | ✅ | nur `in:name,description` (kein README-Rauschen); mit `GITHUB_TOKEN` höheres Limit |
| Semantic Scholar | `api.semanticscholar.org/graph/v1` | ❌ opt-in | ohne `S2_API_KEY` fast immer 429 |

Opt-in: `--sources arxiv,openalex,hackernews,github,semantic_scholar`.

---

## 6. Dedupe und State

- **Dedupe:** jeder Eintrag endet mit `<!-- id:<source>:<id> -->`. Der nächste
  Lauf liest diese Marker aus allen `digest-*.md` und meldet nur Unbekanntes.
  Dadurch funktioniert Dedupe auch auf frischem CI-Checkout ohne State-Datei.
- **State:** `research_digests/state.json` hält nur den letzten Lauf
  (Zeitpunkt, Quellenzähler, Themen, Fehleranzahl, Digest-Liste). Er wird
  **ausschließlich** geschrieben, wenn ein Digest geschrieben wurde — ein
  leerer Lauf lässt den Working Tree unberührt.
- **`latest.json`** wird ebenfalls nur bei tatsächlichem Digest neu geschrieben.

---

## 7. Themen und Optionen

Default: agent memory · model context protocol · LLM tool calling ·
agent evaluation · local LLM inference · AI agent safety.

Eigene Liste: `--topics-file topics.json` (`["…"]` oder `{"topics": [...]}`)
oder `ISAAC_RESEARCH_TOPICS_FILE`.

```bash
--once | --loop --interval 1800
--out research_digests
--sources arxiv,openalex,hackernews,lobsters,github
--max-per-source 4 --days 30
--timeout 20 --delay 1.0
--fixtures datei.json     # deterministisch/offline
--dry-run                 # JSON auf stdout, keine Dateien
```

Zukunfts-datierte Metadaten (z. B. OpenAlex-Journaldaten > heute + 2 Tage)
werden verworfen, damit der Digest nicht von Datums-Artefakten dominiert wird.

Exit-Code: `0`, sobald mindestens eine Quelle funktioniert (Fehler stehen im
Digest unter `source_errors`), `1` nur wenn alle Quellen scheitern.

---

## 8. Verbindung zu Isaac

- Skill `research-watch` beschreibt den Ablauf für den Kernel.
- `tool_catalog` enthält die Feeds im Bundle `research_watch_pack`.
- Zielgebundene Recherche bleibt `goal_inquiry` (kein zielloser Background-Spam).
- Ein Digest ist **kein Fakt**. Übernahme in `memory.py` erfordert Prüfung,
  Quelle und Konfidenz (Skill `memory-curation`).
