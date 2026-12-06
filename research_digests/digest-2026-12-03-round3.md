# Digest 2026-12-03 — Runde 3 (Evidenz-Frische im Gedächtnis, Memory-Staleness-Forschung)

Manuelle Runde, angelegt am 2026-12-03. **Jede Quelle wurde in dieser Session per
`read_url` geöffnet** (HTTP 200); die Datumsangabe stammt jeweils aus der Seite selbst.
Keine Quelle aus `digest-2026-12-03.md` oder `digest-2026-12-03-round2.md` ist hier
wiederverwendet.

Suchachsen: (a) externe OSS-Agent-Runtimes mit Tool-/Memory-/MCP-Schicht,
(b) neue Paper und Debatten zu Agent-Gedächtnis, Tool-/Skill-Architekturen, MCP.

---

## A) Open-Source-Projekte

### 1. Agno — Agenten-Plattform mit Memory, Knowledge, MCP-Server
- Link: https://github.com/agno-agi/agno
- Datum aus der Quelle: Repo erstellt **2022-05-04**, Lizenz **Apache-2.0**
- Was es macht: Orchestrierungsschicht um Agenten (Agents/Teams/Workflows), Memory und
  Knowledge über Sessions hinweg, Tools inklusive MCP-Servern, durable execution und
  Human-Approval vor sensiblen Aktionen.
- Isaac-Relevanz: Agnos „Human approval before sensitive actions“ deckt sich mit Isaacs
  `tool_policy`/`ConfirmationPolicy`; der interessante Unterschied ist durable execution —
  Isaacs Persistenz liegt bei `task_checkpoint.py`, nicht bei der Tool-Ausführung selbst.

### 2. Mastra — TypeScript-Agenten-Framework mit MCP-Server-Autorenschaft
- Link: https://github.com/mastra-ai/mastra
- Datum aus der Quelle: die README nennt kein Erstellungsdatum; Inhalt abgerufen am
  **2026-12-03**. Lizenz: Apache-2.0 für den Kern, `ee/`-Verzeichnisse unter
  Mastra-Enterprise-Lizenz
- Was es macht: Agents/Workflows, Conversation History, Retrieval, „Observational Memory“,
  MCP-Server, die Agenten/Tools als Ressourcen exportieren, plus Evals und Observability.
- Isaac-Relevanz: Mastra zeigt denselben Schnitt wie Isaac (Runtime + MCP-Export + Evals),
  aber mit getrennter Enterprise-Lizenzschicht — ein Muster, das Isaac als MIT-Projekt
  bewusst nicht braucht.

### 3. Memorix — projektspezifisches Gedächtnis für Coding-Agenten über MCP
- Link: https://github.com/AVIDS2/memorix
- Datum aus der Quelle: Repo erstellt **2026-02-14**, Lizenz **Apache-2.0**
- Was es macht: lokale Gedächtnisschichten für Coding-Agenten — Observation Memory,
  Reasoning Memory, Git Memory, Code Memory (mit „memory-to-code freshness“), kuratierte
  Langzeit-Erinnerungen mit Evidenz, Continuity nach Context-Kompaktierung.
- Isaac-Relevanz: „memory-to-code freshness“ ist genau die Frage, die Isaac für seine
  eigenen `data/`-Fakten nicht beantwortet: eine Erinnerung zeigt nicht, ob der Code/Fakt
  noch gilt.

---

## B) Wissenschaftliche Veröffentlichungen

### 4. arXiv 2611.19752 — StaleBench: veraltetes Retrieval isoliert
- Link: https://arxiv.org/abs/2611.19752
- Datum aus der Quelle: eingereicht **15. Nov. 2026**; angenommen bei Findings of EACL 2027
- Kern: 892 echte, sich ändernde Fakten mit Gültigkeitslabels aus der Quelle (Wikidata via
  TempLAMA), nie aus einem Retrieval-Score. Zentrales Ergebnis: **Retrieval-Metriken können
  Memory-Policies rückwärts ranken** — eine Policy und ihr „alles behalten“-Control geben für
  jede Testfrage dieselbe Aussage auf Rang 1 zurück, unterscheiden sich aber um **29,5 bzw.
  65,6 Punkte** in der Reader-Genauigkeit, **wenn kein Datum angezeigt wird**. Neu:
  Contamination@5 rankt korrekt, wo current@1/@5 versagen.
- Isaac-Relevanz: Isaacs `build_retrieval_context()` gab bis heute nur `key/value/confidence/
  source` weiter — ohne Datum. Genau der im Paper gemessene Blindflug.

### 5. arXiv 2609.01852 — The Memory Trust Gap
- Link: https://arxiv.org/abs/2609.01852
- Datum aus der Quelle: eingereicht **1. Sep. 2026**, v2 **16. Nov. 2026**; angenommen beim
  NeurIPS-2026-Workshop PALM
- Kern: Persistent-Memory-Agenten folgen veralteter Information trotz aktueller Evidenz;
  „stale-value reliance“ 0,92–1,00 über Qwen3-Checkpoints. Größere Modelle widerstehen einer
  neutralen alten Notiz, nehmen aber Schaden, **wenn die alte Notiz neuer aussieht**;
  Faktoren: Label, Recency, Quellen-Autorität, Position.
- Isaac-Relevanz: Isaacs `source`-Feld ist vorhanden, aber ohne Zeitbezug — „neuer aussehend“
  ist im Prompt aktuell nicht unterscheidbar.

### 6. EMNLP 2026 — Validity Is Not Visibility: A Lifecycle FSM for Agent Memory
- Link: https://aclanthology.org/2026.emnlp-main.260/
- Datum aus der Quelle: **Oktober 2026** (EMNLP 2026, Budapest, S. 5895–5913)
- Kern: Trennt Gültigkeit von Sichtbarkeit; ein Router entscheidet anhand des Faktenzustands
  und der Query-Absicht, ob ein Fakt gezeigt oder verborgen wird. Führt `ValidMem` ein, das
  jeden Fakt mit Supersedure- und Expiry-Label annotiert und Current-/Historical-Queries paart.
- Isaac-Relevanz: Stützt die hier gewählte Richtung „Zustand sichtbar machen statt Fakten
  wegfiltern“ — Isaacs Fakten sind pro Key eindeutig, also ist Sichtbarkeit der billigere Hebel.

### 7. AACL 2026 — MemGov: deterministische Memory-Governance
- Link: https://aclanthology.org/2026.aacl-long.246/
- Datum aus der Quelle: **November 2026** (AACL 2026, S. 5501–5518)
- Kern: Rohes Retrieval liefert in **47–51 %** der Fälle nachweislich unsichere
  Memory-Kombinationen (must-link/cannot-link-Verletzungen); MemGov repariert deterministisch
  und gibt entweder eine zertifizierte Menge oder ein auditierbares Hindernis-Zertifikat aus.
- Isaac-Relevanz: Ein voller Constraint-Layer wäre ein neuer Architektur-Layer — laut
  `AGENTS.md` außerhalb dieses Schritts. Als Kandidat notiert, nicht gebaut.

---

## C) Debatten / Praxisberichte

### 8. Hacker News 50402212 — „The Components of Agent Memory“ (Anthropic-Artikel)
- Link: https://news.ycombinator.com/item?id=50402212
- Datum aus der Quelle: die Seite zeigt nur eine relative Angabe („20 days ago“) beim Abruf am
  **2026-12-03**; ein absolutes Datum weist sie nicht aus. 190 Punkte
- Kern der Debatte: Der Artikel behandelt vor allem, *wie* Notizen geschrieben werden, nicht,
  ob der Agent sie nutzt; Kommentare nennen genau das als Kernproblem („an incorrect note can
  be carried into every session“).
- Isaac-Relevanz: Isaacs Retrieval ist der Ort, an dem eine falsche/alternde Notiz in jede
  Sitzung getragen wird — dort muss ihr Alter mitkommen.

### 9. ainave — „we traced one fact through the code of 5 memory systems“
- Link: https://ainave.com/blog/agent-memory
- Datum aus der Quelle: **28. Nov. 2026** (Code gelesen am 27./28. November 2026)
- Kern: Ein Kunde ändert seinen Standort, Tage später arbeitet der Agent wieder mit dem alten
  Wert. Code-Lesung von Hermes Agent, Agno, Mem0, Graphiti/Zep, Letta: „Changed facts: Mem0
  keeps both.“ Schreibkosten reichen von 0 zusätzlichen Modellaufrufen bis zu einem Aufruf mit
  7.606-Token-Prompt.
- Isaac-Relevanz: Realer Vorfall, der zu den Papers passt — und ein Argument dafür, Alter
  sichtbar zu machen, statt Schreibpfade umzubauen.

---

## D) Bereiche ohne Neufund in dieser Runde

- **Provider:** in dieser Session keine neue, geöffnete Quelle mit umsetzbarem
  Provider-Ansatz über die Runden 1–2 hinaus. Nichts aufgefüllt.
- **Skills:** nichts Neues gefunden; die Papers aus Runde 1 bleiben der Stand.
- **Tools/MCP:** Das Dual-Era-Thema (Runde 1) und das Metadaten-Pinning (Runde 2) sind
  abgeschlossen; in dieser Runde wurde dazu keine neue, belegbare Lücke geöffnet.

---

## E) Geprüfter Ansatz: Evidenz-Frische im Retrieval sichtbar machen — **umgesetzt**

**Ansatz:** Beim Zusammenbau des Retrieval-Kontexts bekommt jede Erinnerung ihr
Beobachtungsdatum, ihr Alter in Tagen und eine `stale`-Markierung (≥ 30 Tage). Nichts wird
gelöscht, gefiltert oder umsortiert — nur der Zustand wird sichtbar. Quellen: 4, 5, 6, 9.

**Lücke im Code (vor dieser Runde):**
- `memory.py:1056` (alt: `relevant_facts`-Normalisierung) gab nur `key`, `value`,
  `confidence`, `source` weiter — der Zeitstempel `facts.updated` (`memory.py:126`ff, Spalte
  `updated TEXT NOT NULL`) wurde verworfen.
- `memory.py:1109` (alt) gab für Treffer aus `task_results` nur `description`, `result`,
  `score`, `provider` weiter, obwohl `task_results.ts` existiert (`memory.py:146`ff).
- Die vorhandene Zeitlogik war eng: `memory.prioritize_temporal_facts()` (`memory.py:530`) und
  die SQL-Temporal-Bias in `search_facts()` (`memory.py:498–505`) behandeln ausschließlich
  `goal_latest.*` gegen `goal_progress.*` — für alle anderen Fakten gab es keine
  Aktualitätsinformation im Kontext.

**Umgesetzt (klein und vollständig):**
- `memory.py:34` `STALE_EVIDENCE_DAYS = 30`;
  `memory.py:37` `evidence_recency()` parst `updated`/`ts` robust (ISO, mit/ohne `Z`, SQL-Format,
  reines Datum) und liefert `(observed_at, age_days, stale)`; kaputte/fehlende Zeitstempel
  ergeben `("", None, False)` statt einer falschen Behauptung.
- `memory.py:1067` und `memory.py:1118`: Fakten und Task-Ergebnisse im Retrieval-Kontext
  tragen jetzt `observed_at`, `age_days`, `stale`.
- 4 Regressionstests in `tests_phase_a_stabilization.py::TestRetrievalEvidenceFreshness`:
  alter Fakt wird markiert und **behalten**, frischer Fakt ist nicht stale, altes
  Task-Ergebnis zeigt sein Alter, unparsebarer Zeitstempel behauptet nichts.

**Bewusst nicht umgesetzt:**
- Fakten filtern/verwerfen (Quelle 6: Sichtbarkeit ≠ Gültigkeit).
- Constraint-Layer mit must-link/cannot-link (Quelle 7) — neuer Architektur-Layer, laut
  `AGENTS.md` nicht in diesem Schritt.
- Supersedure-/Lebenszyklus-Zustandsmaschine (Quellen 4, 6) — dafür bräuchte die
  `facts`-Tabelle Historie pro Key; das ist ein Persistenz-Umbau und im `AGENTS.md` explizit
  außerhalb des Scopes („broad persistence redesign“).

## F) Grenzen dieser Runde

- Die Änderung macht Alter sichtbar; sie verbessert die Antwortqualität nur, wenn das Modell
  das Datum auch gewichtet — das ist nicht gemessen, nur die Sichtbarkeit ist getestet.
- Der Schwellwert 30 Tage ist eine Setzung, keine Messung aus den Papers.
- Lokal läuft Python 3.12; 3.9/3.10/3.11 nur über die CI-Matrix.
