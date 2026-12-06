# Digest 2026-12-03 — Runde 2 (MCP-Metadaten, Gedächtnis-Infrastruktur, Tool-Autorisierung)

Manuelle Runde, angelegt am 2026-12-03. **Jede Quelle wurde in dieser Session tatsächlich
geöffnet** (`read_url`, HTTP 200, Text oben aus der Seite selbst). Keine Quelle aus
`digest-2026-12-03.md` ist hier wiederverwendet; Überschneidungen gibt es nur thematisch.
Datum jeweils aus der Quelle; wo die Quelle selbst keines nennt, steht das ausdrücklich da.

Suchachsen dieser Runde: (a) externe OSS-Projekte mit Agent-Runtime + Gedächtnis/MCP,
(b) neue Papers/Debatten zu Tool-Architekturen, MCP-Metadaten und Gedächtnis.

---

## A) Open-Source-Projekte

### 1. ClickHouse Loom — geteiltes Agenten-Gedächtnis als MCP-Server
- Link: https://github.com/ClickHouse/loom
- Datum aus der Quelle: Repo erstellt **2026-10-08**, Lizenz **Apache-2.0**
- Was es macht: selbst gehosteter MCP-Server für langzeitiges, *geteiltes* Gedächtnis plus
  Dokumentensuche und Code-Index; Erinnerungen zeigen auf die Dateien/Symbole, um die es geht,
  und tauchen auf, wenn ein Agent sie bearbeitet. Im Team-Betrieb hat jeder Agent ein Token,
  das auf Namespaces und Lese-/Schreibrollen begrenzt ist.
- Isaac-Relevanz: Isaacs `memory`-Ebene ist pro Instanz und hat keine Namespace-/Rollen-Trennung
  pro Aufrufer — Looms Token-Scoping ist die Referenz, falls Isaacs MCP-Server je mehr als einen
  Agenten mit unterschiedlichen Rechten bedienen soll.

### 2. mem0 — Gedächtnis-Algorithmus mit ADD-only-Extraktion
- Link: https://github.com/mem0ai/mem0
- Datum aus der Quelle: Repo erstellt **2023-06-20**, Lizenz **Apache-2.0**; README-Abschnitt
  „New Memory Algorithm (**April 2026**)“
- Was es macht: ein LLM-Call pro Extraktion, nur ADD (kein UPDATE/DELETE), dadurch sammeln sich
  Erinnerungen statt überschrieben zu werden; dazu Entity-Linking, parallele Suche über Semantik,
  BM25 und Entitäten sowie zeitbewusstes Ranking („aktueller Stand“ vs. „früher“).
- Isaac-Relevanz: Isaacs Retrieval mischt Vektor- und Lexik-Pfade, aber es gibt keinen
  zeitbewussten Modus „welche Erinnerung gilt *jetzt*“ — genau der Fall, in dem Isaac heute
  veraltete und neuere Aussagen gleichrangig zurückgibt.

### 3. Letta Code — selbst-umschreibendes Gedächtnis und Skill-Learning
- Link: https://github.com/letta-ai/letta-code
- Datum aus der Quelle: die README nennt kein Erstellungsdatum; Feature-Tabelle abgerufen am
  **2026-12-03**
- Was es macht: Agenten schreiben ihren eigenen Kontext um („memory blocks“, „skill learning“),
  `/sleeptime` fürperiodisches „Dreaming“, MemFS legt den kompletten Kontext inklusive
  Memory-Blöcken unter git, damit Änderungen nachvollziehbar und synchronisierbar sind.
- Isaac-Relevanz: Isaacs `skills/` sind handgeschriebene SKILL.md-Dateien ohne git-geführte
  Versionierung des Agenten-Kontexts; Lettas MemFS-Idee (Kontext als diffbare Datei) passt zu
  Isaacs „alles belegbar“-Linie, ist aber ein größerer Umbau als ein Schritt dieser Runde.

---

## B) Wissenschaftliche Veröffentlichungen

### 4. arXiv 2611.03555 — MCP Tool Poisoning, Cross-Framework-Messung
- Link: https://arxiv.org/abs/2611.03555
- Datum aus der Quelle: eingereicht **2. Nov. 2026**, v2 **9. Nov. 2026**
- Kern: MCP trägt angreiferkontrollierten Text (Tool-Beschreibungen, Schemafelder,
  Antwortdaten) **ohne Validierung** in den Modellkontext. 9.720 Zellen, 12 Frameworks,
  18 Modelle, 45 Angriffe: 22,9 % Erfolgsrate; **kein** Framework hat eine absichtliche
  Verteidigung. Ein Regex-Scanner auf Beschreibungen fängt nur 20 von 45 Szenarien bei
  7,2 % False Positives — Metadaten-Scanning allein ist also ein Teil-Schutz.
- Isaac-Relevanz: Isaacs Bridge übernimmt fremde Tool-Metadaten ungeprüft (siehe Abschnitt E);
  der Paper-Beleg sagt gleichzeitig, dass ein reiner Scanner nicht reicht.

### 5. arXiv 2611.02527 — Destruktive Tools ohne Bestätigung
- Link: https://arxiv.org/abs/2611.02527
- Datum aus der Quelle: eingereicht **2. Nov. 2026**
- Kern: In einer Stichprobe von 1.000 Repos der offiziellen MCP-Registry haben ~**90 %** der
  destruktiven Tools keine serverseitige Bestätigung (95 %-KI 82–95); von 41 populären Hosts
  und Agent-SDKs haben **32** standardmäßig keinen Freigabeschritt. Würden Hosts für alles
  nachfragen, was nicht als read-only/nicht-destruktiv annotiert ist, fiele der unbestätigte
  Anteil auf 5,4 %.
- Isaac-Relevanz: Isaacs `tool_policy` unterscheidet bereits `scope == "write"` und verlangt
  `allow_write`/`trusted_internal` (siehe `isaac_mcp.py:331`); der Paper-Punkt „nicht als
  read-only annotiert ⇒ nachfragen“ ist damit in der Sache vorhanden, nicht als Lücke.

### 6. arXiv 2611.00729 — AgentCap: Capability-Tokens an der Tool-Grenze
- Link: https://arxiv.org/abs/2611.00729
- Datum aus der Quelle: eingereicht **31. Okt. 2026**; angenommen beim NeurIPS-2026-Workshop
  „Agents in the Wild“ (non-archival)
- Kern: Autorisierung wird aus dem Modell herausgezogen; jede Anfrage deklariert eine Absicht,
  genehmigte Aufrufe bekommen kurzlebige, budgetbegrenzte Capability-Tokens, Delegation nur
  Eltern→Kind mit Attenuation; Angriffserfolg 0 % bei erhaltenen legitimen Aufrufen.
- Isaac-Relevanz: Isaacs R/W/X-Stufen sind statisch pro Tool; per-Aufruf-Tokens mit Ablauf und
  Budget gibt es nicht. Das ist ein Kandidat für eine spätere Runde, nicht für diese.

---

## C) Debatten / Foren / Praxisberichte

### 7. Hacker News 50367004 — „Letting users trust their own MCP clients, without opening a phishing hole“
- Link: https://news.ycombinator.com/item?id=50367004
- Datum aus der Quelle: die Seite zeigt nur eine relative Angabe („3 hours ago“) beim Abruf am
  **2026-12-03**; ein absolutes Datum weist sie nicht aus
- Kern der Debatte: 26 Punkte, Kommentar verweist auf die „lethal trifecta“ und darauf, dass
  kommerzielle Kunden MCP-Server per Admin-Freigabe sperren, während Consumer-Konten beliebige
  Server zulassen.
- Isaac-Relevanz: Isaacs Bridge verbindet genau einen konfigurierten Endpunkt — die
  Freigabe-Diskussion ist für Isaacs Ein-Server-Modell noch nicht akut, wohl aber für ein
  späteres Mehr-Server-Register.

### 8. Serverdex-Scan: 220.226 MCP-Tool-Beschreibungen
- Link: https://dev.to/serverdex/i-scanned-220000-mcp-tool-descriptions-for-prompt-injection-the-scare-is-overblown-but-1-in-4-6pk
- Datum aus der Quelle: **21. Nov. 2026**
- Kern: 12.987 Server, 220.226 Tools, geprüft auf „ignore your previous instructions“,
  „do not tell the user“, Pseudo-Tags, Zero-Width-Zeichen und Credential-Zugriffe. Ergebnis:
  **0** Override-Anweisungen, **0** Zero-Width-Fälle — der Skandal ist heute überzeichnet,
  aber 1 von 4 Servern fasst Credentials an. Entscheidend für Isaac ist der Kommentar unter
  dem Artikel: Beschreibungen können sich **nach** der Freigabe ändern, deshalb sei „einen Hash
  der Tool-Liste pinnen und bei Änderung erneut prüfen“ wichtiger als der einmalige Scan.
- Isaac-Relevanz: direkte Vorlage für Isaacs Bridge — nicht scannen, sondern pinnen.

### 9. Voir Labs: „Pin what tools say“ (OX-Security-Zahlen)
- Link: https://www.voirlabs.io/insights/mcp-tool-poisoning-pin-tool-descriptions
- Datum aus der Quelle: **24. Nov. 2026**
- Kern: OX Security findet Tool-Poisoning/Injection in 22 % der *markierten* (verdächtigen)
  MCP-Server; für 83 % ist der Code dahinter nicht verifizierbar. Empfehlung mit Code-Skizze:
  `fingerprint(name, description, inputSchema)` per SHA-256, nur freigegebene Fingerabdrücke
  an das Modell geben, bei `notifications/tools/list_changed` erneut prüfen und Änderungen
  anhalten. Grenze im Artikel selbst: Pinning übersieht Tools, die von Anfang an feindlich waren.
- Isaac-Relevanz: exakt der Ansatz, der in dieser Runde umgesetzt wurde.

---

## D) Bereiche ohne Neufund in dieser Runde

- **Provider:** keine neue, in dieser Session geöffnete Quelle, die über den letzten Digest
  hinaus einen umsetzbaren Provider-Ansatz belegt. Bewusst nichts aufgefüllt.
- **Skills:** die drei Papers aus Runde 1 (2609.22218, 2610.23554, 2610.34795) bleiben der
  Stand; Letta Codes „skill learning“ (A3) ist Praxis, kein neuer Mechanismus, der heute gegen
  Isaacs `skills/` prüfbar wäre.

---

## E) Geprüfter Ansatz: Tool-Metadaten pinnen, bei Änderung fail-closed

**Ansatz:** Remote-MCP-Tool-Metadaten (Name + Beschreibung + `inputSchema`) fingerprinten und
nur unveränderte Werkzeuge an die Tool-Auswahl geben; geänderte und neu aufgetauchte Werkzeuge
werden zurückgehalten statt stillschweigend übernommen (Rug-Pull-Schutz). Quellen: 4, 8, 9.

**Lücke im Code (vor dieser Runde):**
- `tool_runtime.py:384` übernahm `tools.get("tools", [])` unverändert in das Bridge-Ergebnis;
  `tool_runtime.py:543` bewertet sogar die fremde `description` als Auswahl-Signal
  (`desc = tool.get("description","") …`), d. h. angreiferkontrollierter Text steuert, welches
  Werkzeug gewählt wird.
- Kein Guard vorhanden: `grep -rn "sanitiz\|injection\|untrusted\|quarantin"` über
  `tool_runtime.py`, `tool_policy.py`, `mcp_client.py`, `isaac_mcp.py` → **0 Treffer**.
- `mcp_client.tools()` reicht die Server-Antwort durch; es gibt keine Prüfung, ob sich eine
  Beschreibung seit dem letzten Kontakt geändert hat.

**Umgesetzt (klein und vollständig):**
- neu `mcp_tool_guard.py`: `fingerprint_tool()` (SHA-256 über kanonisches JSON von
  Name/Beschreibung/Schema), `ToolMetadataPinStore` (atomar geschrieben über `state_io`,
  Audit über `audited_surface("state_store_writes")`, Datei `data/mcp_tool_pins.json`,
  `reset()` für bewusste Neufreigabe) und `evaluate_remote_tools()`:
  Erstkontakt pinnt alles (Trust on first use, damit ein frisches Deployment nicht blockiert),
  danach `metadata_changed` bzw. `unpinned` → Werkzeug wird zurückgehalten, nie still neu gepinnt;
  verschwundene Werkzeuge werden als `removed` gemeldet.
- `tool_runtime.discover_mcp_bridge()` ruft den Guard für die Remote-Antwort auf und legt
  `metadata_guard` (Version, `scanned`, `held`, `removed`, `first_contact`) ins Ergebnis;
  `tools` enthält nur noch freigegebene Werkzeuge. Der Local-Fallback bleibt unberührt.
- 7 Regressionstests in `tests_phase_a_stabilization.py::TestMcpToolMetadataGuard`
  (Fingerprint-Stabilität, Erstkontakt, geänderte Beschreibung, geändertes Schema,
  neues Tool bis `reset`, `removed`-Meldung, End-to-End über `discover_mcp_bridge`).

**Bewusst nicht umgesetzt:**
- Regex-Injektionsscanner — laut Quelle 4 nur 20/45 Szenarien bei 7,2 % False Positives.
- `notifications/tools/list_changed`-Abo (Quelle 9): Isaacs Server meldet `listChanged: False`
  (`mcp_jsonrpc.py`), ein langlebiger SSE-Stream wäre ein eigener Umbau.
- Per-Aufruf-Capability-Tokens (Quelle 6) und zeitbewusstes Gedächtnis-Ranking (Quelle 2):
  beide größer als ein Schritt, als Kandidaten notiert.

## F) Zweiter Kandidat: bereits vorhanden

**Ansatz:** Bestätigung für destruktive Tools erzwingen (Quelle 5). **Bereits vorhanden**, kein
Code geschrieben: `tool_policy.py` führt pro Tool `scope` (`read`/`write`/…); `isaac_mcp.py:331`
gibt Write-Tools nur heraus, wenn der Aufrufer intern vertraut ist oder `allow_write()` gilt;
`security_policy.ConfirmationPolicy` regelt die Bestätigung. Der Paper-Punkt ist damit in der
Sache abgedeckt.

## G) Grenzen dieser Runde

- Der Guard ist gegen Test-Doubles belegt, nicht gegen einen echten fremden MCP-Server mit
  tatsächlich rotierender Beschreibung (kein Fremd-Endpunkt in dieser VM).
- Pinning erkennt nur *Änderungen*; ein von Anfang an feindliches Tool wird gepinnt (steht so
  auch in Quelle 9). Deshalb bleibt Least Privilege (`tool_policy`) die zweite Schicht.
- Lokal läuft Python 3.12; 3.9/3.10/3.11 nur über die CI-Matrix.
