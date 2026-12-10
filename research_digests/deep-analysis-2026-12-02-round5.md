# Isaac — Tiefenanalyse Runde 5 (2026-12-02)

**Auftrag:** ≥50 Projekte, die in Runde 1 (83), Runde 2 (95), Runde 3 (53) und Runde 4 (77)
**nicht** vorkamen, gegen die Einzigartigkeitsfrage prüfen — Schwerpunkt Auditierbarkeit,
Provenienz, Zertifikate, Replay, Entscheidungs-Traces, Governance, Skill-/Tool-Märkte.
Gesucht wurden gezielt Mechanismen, die in den Vorrunden **noch nicht als Kandidat** geprüft
wurden.

**Status:** Research-Artefakt. **Keine** Runtime-, Verfassungs- oder Code-Änderung.
Die offene Freigabe P2 (`decision_trace.py` + `audit.py`) wurde **nicht** angefasst.

**Umfang:** **72 analysierte Projekte**, alle in dieser Runde neu, jedes mit tatsächlich
abgerufener URL (HTTP 200 am 2026-12-02), keines in den Vorrunden geführt.

**Vorrunden:** [`Runde 1`](deep-analysis-2026-11-30.md) · [`Runde 2`](deep-analysis-2026-11-30-round2.md) · [`Runde 3`](deep-analysis-2026-12-01-round3.md) · [`Runde 4`](deep-analysis-2026-12-02-round4.md)

**Nicht neu aufgebaut (in Vorrunden widerlegt und hier nur als Vergleich genannt):**
Hash-Kette + Replay-Zertifikat · Regel-Lebenszyklus mit Re-Test · Widerspruch behalten mit
belegtem Gewinner · Skill-Installation als Vertrag · Zwei Leser ein Byte. Diese Runde sucht
**andere** Mechanismen: Löschen, Ausfuhr, Rücknahme, Vergiftung, Wurzel-Vertrauen, Zitatbindung,
Wissenslücken.

---

## 0. Suchfelder dieser Runde

| Feld | Warum neu | Ergebnis |
|------|-----------|----------|
| Lösch-Nachweis (Verifiable Deletion) | In vier Runden nie als Kandidat geprüft | 9 Systeme — **vollständig besetzt**, inkl. Rest-Scan und Zertifikat |
| Modell-/Prompt-Provenienz | Bisher nur Skills signiert, nicht die Gewichte/Prompts | 6 Systeme/Standards — **besetzt** |
| Ausfuhr / Exit / Evidenzpaket | „Besitzer nimmt alles mit“ war nie Kandidat | 9 Systeme — **besetzt** |
| Gedächtnis-Vergiftung | Bisher nur Konflikte, nicht Angriffe | 7 Systeme — **besetzt**, inkl. Lineage nach Ableitung |
| Rücknahme (Undo/Saga) | Bisher nur Gates, nicht Rücknahme | 6 Systeme — **besetzt** |
| Guardrail-Evidenz | Bisher nur Regeln, nicht deren geprüfte Wirkung | 10 Systeme — **besetzt** |
| Content Credentials (C2PA) | Nie geprüft | 8 Systeme/Standards — **besetzt** |
| Zitat-/Grounding-Nachweis pro Satz | Nie geprüft | 9 Systeme — **besetzt** |
| Vorfall-Schemata | Nie geprüft | 8 Systeme/Standards — **besetzt** |

**Wichtig:** Diese Runde sollte einen **neuen** Kandidatenraum öffnen. Sie hat neun Räume
geöffnet — und in acht davon war die Fläche sofort zu.

---

## 1. Befund vorab: die neuen Räume sind genauso zu wie die alten

Runde 4 endete mit „kein Kandidat trägt als Einzigartigkeit". Runde 5 verschiebt die Frage und
prüft, was Isaac mit seinen Daten und Entscheidungen **nach** der Entscheidung tun könnte:
löschen, ausführen, zurücknehmen, belegen. Auch dort gilt: jedes einzelne Stück ist gebaut.

Drei Befunde sind für Isaac direkt relevant und unangenehm:

1. **Löschen mit Beweis ist ein Produkt.** [inspeximus](https://github.com/DanceNitra/inspeximus)
   löscht hart, **einschließlich der Zusammenfassungen, die den Inhalt geerbt haben**, legt einen
   inhaltsfreien Grabstein und stellt ein `erasure_certificate()` aus, das Dritte ohne privaten
   Schlüssel prüfen; dazu `scan_residue(root, values)`, das die Bytes liest, statt dem
   Löschbefehl zu glauben. Es nennt selbst die Grenze: „It covers this store only, not a vector
   index, prompt logs, or backups."
2. **Ausfuhr mit Beweis ist ein Standard in Arbeit.** [Portable Memory](https://github.com/MacPaw/portable-memory)
   (MacPaw) definiert ein `.mem`-Bündel (JSONL + Manifest + Prüfsummen) und macht „verifiable
   deletion" zur **Zulassungsbedingung** der Konformitätsstufe L2: „you must prove a deleted item
   is unreachable via every retrieval route, not merely removed from a table."
3. **Widerruf plus Rücknahme ist gebaut.** [revoco](https://github.com/rsh1k/revoco) plant die
   Rücknahme **vor** der Aktion, übt sie an einem Canary und rollt den ganzen Teilbaum einer
   widerrufenen Berechtigung zurück — einschließlich Evidenz in einer hash-verketteten Kette.

**Konsequenz für die Mission:** Nach 380 Einträgen (83 + 95 + 53 + 77 + 72) ist die Antwort
weiterhin **nein**. Neu ist die Breite des Negativbefunds: neun Mechanismus-Räume geprüft, acht
vollständig besetzt, einer (Wissenslücke belegen) ohne Treffer — und dieser eine ist zu klein für
einen Burggraben.

---

## 2. Projekt-Inventar — 72 neue Einträge

72 paarweise verschiedene Einträge, geprüft gegen 307 Namen und 323 URLs der Vorrunden
(Schnittmenge der URLs leer; Namenskollisionen in §4 markiert). Spalte 3 sagt, was Isaac daraus
lernen kann oder wovon er sich abgrenzen muss.

### 2.1 Lösch-Nachweis: „gelöscht“ ist kein Beweis, „nachprüfbar gelöscht“ schon

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [inspeximus](https://github.com/DanceNitra/inspeximus) | Harte Löschung pro Subjekt inklusive abgeleiteter Zusammenfassungen, inhaltsfreier signierter Grabstein, `erasure_certificate()` für Dritte prüfbar, `scan_residue()` liest die Bytes statt dem Befehl zu glauben; `provenance()` nennt die Policy, die jeden Wert ersetzt hat, und ein `limits`-Feld | Lernen: **Löschung braucht einen Rest-Scan**, nicht nur ein `delete()`. Abgrenzen: deckt nur diesen Store, nicht Vektorindex/Logs/Backups — genau Isaacs offene Stelle |
| [deleteceipt](https://github.com/deleteceipt/deleteceipt) | Hash der Datei **vor** der Verarbeitung festgeschrieben, nach Löschung signierter JSON-Receipt (HMAC oder ECDSA P-256) mit Manifest aller gelöschten Dateien; hash-verkettetes Audit-Log; ohne Server prüfbar | Lernen: **Hash vor der Verarbeitung** ist die Voraussetzung, sonst ist der Receipt wertlos. Abgrenzen: Datei-Ebene, kein Gedächtnis |
| [Lethe (bluetieroperations)](https://github.com/bluetieroperations-create/lethe) | Tag pro Subjekt, Löschung aus Vektorstore, RAG-Index, Caches und Logs, danach Prüfung, ob die Datensätze weg sind, Ed25519-Zertifikat (`lethe.cert/3`), das seinen Geltungsbereich selbst nennt; selbst gehostet | Lernen: Zertifikat muss den **Geltungsbereich** nennen. Abgrenzen: v0.2, Pinecone nur gegen Mock getestet |
| [Lethe (yerramsettysuchita)](https://github.com/yerramsettysuchita/lethe) | „Polygraph“ für Gedächtnis: Probe-Batterie vor und nach der Löschung, Kaskaden-Löschung über Graph-Kanten, Urteil `ERASURE INCOMPLETE` vs. `ERASURE VERIFIED`, Merkleroot über alle Proben im Zertifikat | Lernen: **Verhalten vor/nach messen** ist stärker als Byte-Vergleich. Abgrenzen: modellabhängiger Richter (LLM) im Urteil |
| [verifiable-delete](https://github.com/ephemeral-social/verifiable-delete) | Threshold-Crypto-Shredding, W3C-VC-Löschbelege, öffentlicher Merkle-Transparenz-Log, automatisches Nachscannen; jede Löschung von unabhängigen Parteien bezeugt | Lernen: **mehrere Zeugen** statt eines Betreibers. Abgrenzen: Cloudflare-Adapter, Online-Log |
| [Attestari](https://github.com/attestari/attestari) | Pro Subjekt eigener Schlüssel; `forget()` zerstört den Schlüssel (Crypto-Shred), Inhalt unlesbar, signiertes `DeletionCertificate`, hash-verkettetes Audit bleibt gültig **auch nach** der Löschung | Lernen: Beweis muss die Löschung **überleben**. Abgrenzen: eigener Memory-Stack |
| [mentedb](https://github.com/nambok/mentedb) | `erase` + Verifikation: scannt nach dem Löschen jede Datei im Datenbankordner nach Inhalt und Embedding-Bytes, liest WAL-Einträge, meldet Treffer mit Datei und ID; Grenze: Inhalte unter 16 Bytes werden nicht gesucht | Lernen: **Embeddings sind Kopien** — sie müssen mitgelöscht und mitgeprüft werden. Abgrenzen: Bibliothek ohne Zertifikat |
| [ErasureProof](https://github.com/dsk-dev-ai/erasureproof) | Identität aus aktuellen und historischen Kennungen rekonstruieren, Kopien über DBs, Replicas, Indizes, Analytics, Archive und Backups finden, in Abhängigkeitsreihenfolge löschen, Rest prüfen, beglaubigte Attestation ausstellen | Lernen: **Reihenfolge** der Löschung ist Teil des Beweises. Abgrenzen: Betriebsplattform |
| [Zombie Delete](https://www.zombiedelete.com/) | Löschquittung (CVDR) mit Merkle-Übergang und Ed25519, im Browser nachrechenbar, plus „Tombstone“, der ein erneutes Schreiben desselben Datensatzes ablehnt | Lernen: **Wiedereinfügen verhindern** gehört zum Löschvertrag. Abgrenzen: kommerzielle Plattform |

### 2.2 Modell- und Prompt-Provenienz: die Gewichte sind signiert, lange bevor Isaac es braucht

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [sigstore/model-transparency](https://github.com/sigstore/model-transparency) | Modell signieren (Sigstore, klassische Schlüssel, PKCS#11); Signatur als Sigstore-Bundle mit DSSE-Umschlag und in-toto-Statement darüber, welche Dateien das Modell ausmachen | Lernen: **Signaturen über Dateilisten**, nicht über einen Ordner. Abgrenzen: Signatur sagt nichts über Laufzeit |
| [OpenSSF Model Signing (OMS)](https://github.com/ossf/model-signing-spec) | Standard für eine abgetrennte Signaturdatei im Modellordner, PKI-agnostisch (Bare Key, Zertifikatskette, Sigstore keyless), beliebig große Modelle, beliebige Formate | Lernen: **Format-Standard**, nicht Werkzeug — so etwas fehlt Isaacs Exporten. Abgrenzen: betrifft Isaacs eigene Artefakte, nicht die fremden Gewichte |
| [modelsign](https://pypi.org/project/modelsign/) | Laufzeit-Attestierung: signiert **pro Antwort** eine Aussage, die das beim Laden geprüfte Modell benennt (Schlüssel, Gewichts-Hash, Hash der Identitätskarte, Output-Hash); sagt selbst, was es nicht beweist („not proof the computation happened“) | Lernen: **Laufzeit-Bindung** statt Datei-Signatur — genau die Lücke zwischen „Modell ist signiert“ und „dieses Modell hat geantwortet“. Abgrenzen: Betreiber-Claim, kein Beweis ohne TEE |
| [LLM Supply Chain Attestation](https://github.com/ogulcanaydogan/LLM-Supply-Chain-Attestation) | Fünf typisierte Attestierungen (Prompt, Korpus, Eval, Routing, SLO), Sigstore keyless, OCI-Verteilung, OPA-Durchsetzung; Prompt-Attestierung deckt System-Prompts, Vorlagen, Tool-Schemata und Safety-Policies | Lernen: **Eval-Attestierung an Prompt+ Korpus-Version binden** — das ist die Form, die Isaacs Regeln bräuchten. Abgrenzen: Supply-Chain-Werkzeug, kein Kernel |
| [CommitLLM](https://github.com/lambdaclass/CommitLLM) | Commit-and-Audit für offene Gewichte: Anbieter liefert kompakten Receipt, Trace-Daten werden nur bei Anfechtung geöffnet, Prüfer verifiziert auf CPU gegen Gewichte, Deployment-Konfiguration, Transkript und Decode-Policy | Lernen: **Commit öffnen, nicht immer offenlegen** — Datenschutz und Beweis zusammen. Abgrenzen: GPU-/Provider-Zuschnitt |
| [Toolkit ML Provenance](https://github.com/AKIVA-AI/toolkit-ml-provenance) | SHA-256 je Datei in ein Manifest, optional Ed25519-signiert, später gegen den Bestand geprüft; CycloneDX-ML-BOM mit Modellkarte, Basis-Modell-Lineage; unsicherer Pickle wird blockiert | Lernen: **BOM als Nebenprodukt** der Hashes. Abgrenzen: Build-Artefakte, nicht Entscheidungen |

### 2.3 Ausfuhr, Exit und Evidenzpaket: „mitnehmen und prüfen“ ist gelöst

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Lyntway Portability](https://lyntway.com/portability) | Receipt als JSON in RFC-8785-Form, Ed25519-signiert, auch als COSE_Sign1; Schlüssel unter `/.well-known/`; Verifier Apache-2.0 ohne Abhängigkeiten; Log mit Inclusion-/Consistency-Proofs; Prüfung in „etwa dreißig Zeilen“ ohne eigenes Werkzeug möglich | Lernen: **Ein Receipt muss ohne uns prüfbar sein** — das ist die Latte für Isaacs Exporte. Abgrenzen: gehosteter Dienst |
| [Portable Memory](https://github.com/MacPaw/portable-memory) | Offenes `.mem`-Bündel (JSONL + Manifest + Prüfsummen), verlustfreier Hin- und Rückweg inklusive fremder Felder als `ext`, **verifiable deletion als L2-Bedingung**, Governance offen | Lernen: **Vollständigkeit der Ausfuhr** ist Prüfkriterium, nicht Versprechen. Abgrenzen: MacPaw-Standard, noch kein Isaacs-Format |
| [FileOnChain](https://fileonchain.org/) | Datei oder ganzen Agentenlauf hashen, signieren, verankern, ein portables Evidenzpaket ausgeben; Verifier läuft lokal; standardmäßig verlassen **nur Hashes** die Maschine | Lernen: „hash-only by default“ ist Datenschutz durch Voreinstellung. Abgrenzen: Blockchain-Verankerung widerspricht lokal-only |
| [1F916](https://1f916.org/) | Agent hält Signaturschlüssel, Handlungen und versiegelte Erinnerungen bilden ein Append-only-Log, alle fünf Minuten von externen Zeugen gegengezeichnet; Export als signiertes Dossier; **„Exit ist ein Protokollrecht“** | Lernen: Ausfuhr als **Recht**, nicht als Funktion. Abgrenzen: öffentliche Registry, nicht privat |
| [AgentMem](https://github.com/AgentMem/agentmem) | Record je Aktion mit Seal, Export als Audit-Log (JSON/CSV) im Sinne von EU-AI-Act Art. 12, `attest certify` signiert ein Zertifikat **über einen ganzen Zeitraum** (Zählungen, Kettenzustand, Digest der Seals), Notar zeitstempelt | Lernen: **Zeitraum-Zertifikat** statt Einzelereignis — passend für „diese Woche“. Abgrenzen: Hub/Notar als zusätzliche Instanz |
| [ProofPack](https://github.com/jlov7/ProofPack) | Agentenlauf als tragbares Bündel: geordnetes Ereignislog, Policy-Entscheid pro Ereignis, RFC-6962-Merkle-Baum, Ed25519-Receipt, optional Zeitanker und Threshold-Signaturen, selektive Offenlegung | Lernen: **selektive Offenlegung** — der Besitzer zeigt nur, was er zeigen will. Abgrenzen: TypeScript-Stack, kein Kernel |
| [EXIT Protocol](https://github.com/CellarDoorExits/exit-door) | Signierte Abschiedsmarker (W3C-VC, ~335 Byte) mit Merkleroot der eigenen Linie: wann, wie, warum gegangen; offline prüfbar, unabhängig von der alten Plattform | Lernen: **Abschied als Beleg** ist ein eigenes Artefakt. Abgrenzen: Agenten-zu-Plattform, nicht Mensch-zu-Kernel |
| [ProofStamp](https://github.com/Proof-Stamp/ai) | Sitzungsartefakt mit Evidenz, Provenienz, **Auslassungen und Grenzen** plus Abdeckungsurteil; getrennter Receipt mit Bytegröße und SHA-256; Fingerprint bewusst nicht im Artefakt selbst | Lernen: **Grenzen und Auslassungen mitliefern**. Abgrenzen: Host-Integrationen, kein Gedächtnis |
| [zmem](https://github.com/zerkerlabs/zmem) | Memory-Store mit Prove-Schema: Export als portable Aussage aus einem geprüften Receipt-Bündel, lokale Nachprüfung der Receipt-Hashes und Anker vor der Weitergabe, Lineage für Session- und Restore-Mutationen | Lernen: Export **nach** lokaler Nachprüfung, nicht vorher. Abgrenzen: eigener Store |

### 2.4 Gedächtnis-Vergiftung: Herkunft bleibt sichtbar, auch nach Ableitung

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [MAPLE-Guard](https://arxiv.org/abs/2608.00426) | Vier Tore im Lebenszyklus: Schreiben (abweisen/quarantänisieren), Abrufen (filtern), Befördern privat→geteilt, Wiederverwendung zwischen Agenten; gemeinsame Metadaten, damit ein verdächtiger Eintrag überall erkannt wird | Lernen: **ein Verdacht, vier Tore** — Metadaten müssen reisen. Abgrenzen: Multi-Agent-Benchmark, setzt verlässliche Metadaten voraus |
| [OWASP Agent Memory Guard](https://github.com/OWASP/www-project-agent-memory-guard) | SHA-256-Baselines gegen Änderungen außerhalb des Systems, Detektoren (Injection, PII, Größenanomalie, Selbstverstärkung), Policy `allow`/`redact`/`quarantine`/`block`, `SecurityEvent` pro Entscheid, Snapshots für Rollback, **`source_class`** (externes Tool, Nutzer, Agent, System) auf jedem Schreibvorgang | Lernen: `source_class` als Pflichtfeld — Isaacs Erinnerungen haben keine Herkunftsklasse. Abgrenzen: Middleware für Fremdframeworks |
| [A-MemGuard](https://proceedings.mlr.press/v306/wei26ac.html) | Gedächtnis prüft sich selbst: Konsens-Validierung über mehrere verwandte Erinnerungen, plus **zweites Gedächtnis** für „Lektionen“ aus erkannten Fehlern, das vor künftigen Aktionen gelesen wird | Lernen: aus Angriffen werden Lektionen — das ist Isaacs Lernpfad, sicherheitsseitig. Abgrenzen: forschungsnah, ohne Audit-Trail |
| [SMSR](https://arxiv.org/abs/2606.12703) | HMAC-SHA256-Herkunftsetikett beim Schreiben plus randomisierte Ablation beim Abruf mit Urteils-Mehrheit; beweist ein Unmöglichkeits-Resultat: **ohne Herkunft kann kein Filter gegen adaptive Injektion zertifizieren**; hypergeometrisches Zertifikat | Lernen: Herkunft ist nicht Optionales, sondern Voraussetzung für Zertifizierbarkeit. Abgrenzen: formale Garantie gilt nur für ihr Modell |
| [MemLineage](https://arxiv.org/abs/2605.14421) | Lineage-Propagation: eine abgeleitete Erinnerung erbt das Etikett „Derived-Untrusted“; das Gate für sensible Aktionen feuert auf solchen Ketten nicht; schließt die Lücke, die Signatur-only-Verfahren offen lassen | Lernen: **Ableitung darf das Etikett nicht waschen**. Abgrenzen: Paper, kein Produkt |
| [TMA-NM](https://arxiv.org/abs/2606.24322) | Nicht-manipulierbare, herkunftsgebundene Autorität: Schreiben bindet Herkunft, Erhebung braucht Sybil-resistente Bestätigung durch mehrere Quellen; 0 % Erfolg bei direkten und Laundering-Angriffen, mit TLA+-Modellen | Lernen: „Bestätigung durch mehrere unabhängige Quellen“ vor dem Befördern. Abgrenzen: Forschungsprototyp |
| [SAGE-Mem](https://github.com/AGAMPANDEYY/sage-mem) | Trennt flüchtige **Evidenz** von dauerhafter **Überzeugung**: Beobachtungen dürfen in Evidenz, werden aber nur bei ausreichender, unabhängiger, konfliktfreier Stützung zur Überzeugung befördert; Aufnahmequote 0,004 statt 1,000 | Lernen: **Evidenz und Überzeugung getrennt speichern** — genau Isaacs fehlende Trennung. Abgrenzen: multimodal, Workshop-Paper |

### 2.5 Rücknahme: Undo ist Infrastruktur geworden

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [agent-undo (AAH20)](https://github.com/AAH20/agent-undo) | Write-Ahead-Log jedes verändernden Tool-Aufrufs mit deklarierter Gegenaktion, Rücknahme in umgekehrter LIFO-Reihenfolge, Sagas über MCP-Tools | Lernen: **Gegenaktion wird beim Ausführen registriert**, nicht danach gesucht. Abgrenzen: MCP-Zuschnitt, Namenskollision (eine zweite Version war 404, §4) |
| [fannypack-agents](https://github.com/nikhilkulkarni1755/fannypack-agents) | Aktions-Ledger, das **selektive Rücknahme** erlaubt: eine Aktion zurücknehmen und alles stehen lassen, was nie von ihr abhing; drei Klassen (nichts zu tun, umkehrbar, unumkehrbar) und ausdrückliche Verweigerung statt Vortäuschung | Lernen: **Abhängigkeiten entscheiden über Rücknahme**, nicht die Zeitfolge. Abgrenzen: Latenz-Optimierung als Hauptversprechen |
| [agent-rollback](https://github.com/vishrk/agent-rollback) | Saga-Schritt je Tool-Call mit gepaarter Kompensation, Rollback bis zu einem Checkpoint, harter Halt, wenn eine Kompensation selbst scheitert (kein stilles Überspringen) | Lernen: **Fehlschlag der Rücknahme ist ein eigener Fehlerzustand**. Abgrenzen: Demo-Stack (SQLite-Sandbox) |
| [revoco](https://github.com/rsh1k/revoco) | Plant die Rücknahme **vor** der Aktion (nur dann existiert der Vorher-Zustand), übt sie an einem Canary, rollt den ganzen Teilbaum einer widerrufenen Berechtigung zurück, Evidenz in einer hash-verketteten Kette; „unrecoverable blast radius“ als eigene Kennzahl | Lernen: Rücknahme **vor** der Aktion planen und üben; Widerruf und Undo gehören zusammen. Abgrenzen: Berechtigungs-Modell nötig, das Isaac nicht hat |
| [Toffoli](https://github.com/theo-ai-lab/toffoli) | Klassifiziert jeden protokollierten Schritt als umkehrbar/kompensierbar/unumkehrbar, erzeugt einen ausführbaren Restitutionsplan und eskaliert den unumkehrbaren Rest an einen benannten Menschen; Ausführung nur nach Freigabe | Lernen: „Restitution planen, nicht still ausführen“ ist die richtige Vorsicht. Abgrenzen: plant nur, führt nicht aus |
| [doover](https://github.com/CaydenChik/doover) | PreToolUse-Hook parst Shell-Befehle, klassifiziert Destruktives, snapshotet betroffene Pfade (copy-on-write, content-addressed), journalt in SQLite, PostToolUse hält Nachher-Zustand; Rücknahme per Befehl | Lernen: **Snapshot vor dem Befehl**, auch für Dateien, die Git nie sah. Abgrenzen: Claude-Code-Hook |

### 2.6 Guardrail-Evidenz: Wirkung wird gemessen und publiziert

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [llm-guardrail-eval (Gauntlet)](https://github.com/JohnsonManuel/llm-guardrail-eval) | 120 dokumentierte Angriffe, deterministische Grader, fünf kumulative Verteidigungsschichten, **McNemar-Test pro Schicht** („hat diese Schicht geholfen?“), Fehlablehnungsrate als Preis; Ergebnis: zwei Modelle gleich sicher, aber unterschiedlich teuer im Fehlablehnen | Lernen: Schichtwirkung **paarweise** testen, nicht als Punktwert. Abgrenzen: Eval-Harness, kein Laufzeitschutz |
| [agent-redteam-benchmark](https://github.com/radeksixi/agent-redteam-benchmark) | Sieben Red-Team-Werkzeuge gegen einen echten Agenten, Bewertung **am Draht** durch deterministische Orakel statt aus den Selbstberichten der Werkzeuge; 70–97 % der Meldungen waren Fehlalarme; ein Business-Logik-Fehler wurde vom LLM-Richter übersehen | Lernen: **Selbstbericht eines Prüfers ist keine Evidenz** — auch nicht bei Sicherheitswerkzeugen. Abgrenzen: Benchmark, kein Produkt |
| [DefenseClaw Guardrail-Benchmarks](https://cisco-ai-defense.github.io/defenseclaw/docs/guardrail/benchmarks) | Misst Precision/Recall, Fehlalarme, Latenz und Kosten pro 1.000 Aufrufe für vier Konfigurationen; zeigt offen, dass mehr Prüfung Recall hebt und Precision senkt | Lernen: Kosten und Latenz gehören in den Guardrail-Beleg. Abgrenzen: Vendor-Doku |
| [Jev Guardrail Evaluation](https://github.com/Ruchith1018/jev-guardrail-evaluation) | Unabhängige Auswertung eines fremden Guardrails: 6.991 Aufrufe, sechs Tests, AUC je Datensatz, Schwellenwert-Transfer zwischen Eingabearten, Schwächen (ROT13, umgekehrter Text, Hindi) offen benannt | Lernen: **Schwellenwerte übertragen sich nicht** zwischen Eingabeklassen. Abgrenzen: Einzelstudie |
| [Jev Guardrail Benchmark](https://github.com/randilt/jev-guardrail-benchmark) | Zwei Benchmarks: Inhaltssicherheit (1.197 markierte Prompts) und echter Agenten-Workflow (AgentDojo) mit Injektionen in Tool-Ergebnissen, je mit/ohne Guardrail im Gateway | Lernen: Guardrails müssen **im Workflow** gemessen werden, nicht nur auf Prompts. Abgrenzen: Gateway-spezifisch |
| [agent-redteam (arnavsharma09)](https://github.com/arnavsharma09/agent-redteam) | Template-Angriffe, UCB1-Suche nach Angriffen, Guardrail mit **Argument-Herkunft (Taint)**, Wilson-Konfidenzintervalle; Vergleich mehrerer Guardrail-Stufen je Aktionsklasse | Lernen: Taint am Argument schlägt Prompt-Filter bei Exfiltration. Abgrenzen: Forschungs-Harness |
| [StepShield](https://github.com/glo26/stepshield) | Benchmark für **temporale** Guardrails: 9.429 Trajektorien mit Schritt-Annotationen, misst nicht ob, sondern **wann** eingegriffen werden soll; LLM-Richter 95,4 % Recall bei 5,6 % Falsch-Positiven | Lernen: „wann eingreifen“ ist eine eigene Metrik. Abgrenzen: Benchmark |
| [guardrail-layer](https://github.com/rishrav/guardrail-layer) | Vier Konfigurationen mit Ablationen: ohne Herkunft steigen Angriffe (3,8 %), ohne Richter sinkt Nutzen, „degraded mode“ (simulierte Transfers, weiches Löschen) gewinnt 11 Punkte Nutzen zurück | Lernen: **degraded mode** als eigene Stufe — Isaac hat heute nur erlauben/verweigern. Abgrenzen: Einzelprojekt |
| [exfilbench](https://github.com/bekonty/exfilbench) | Reproduzierbarer Benchmark für Datenabfluss: Kanariengeheimnis, Kodierungen (Base64, Zero-Width, Markdown-Bild-URL), Ranking nach Recall bei festem Falsch-Positiv-Budget (5 %) mit Bootstrap-Intervallen | Lernen: **Recall bei fixem Falsch-Positiv-Budget** ist die ehrliche Vergleichszahl. Abgrenzen: kleiner Korpus |
| [SafePyramid](https://github.com/bytedance/safepyramid) | Hierarchischer Benchmark für In-Context-Policy: 1.000 Gespräche, 3.000 Anwendungs-Policies, 61.699 natürliche Regeln; Aufgabe: **jede verletzte Regel finden**, nicht eine Ja/Nein-Antwort | Lernen: Regelverletzung pro Regel ausweisen statt Gesamturteil. Abgrenzen: Benchmark von ByteDance |

### 2.7 Content Credentials: Herkunft am Artefakt selbst

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [C2PA-Spezifikation 2.5](https://spec.c2pa.org/specifications/specifications/2.5/specs/C2PA_Specification.html) | Manifest mit **harter Bindung** an die Bytes, Assertions (Aktionen, Werkzeug, Modell), Ingredient-Kette für Vorläufer; Validator prüft Signatur und Bindungen | Lernen: Assertion-Modell ist die reifste Form für „was hat das erzeugt“. Abgrenzen: Medienformat-Standard, nicht Entscheidungslog |
| [contentauthenticity.org (Open-Source-Tools)](https://opensource.contentauthenticity.org/docs/getting-started) | SDK schreibt Hashes geschützter Inhalte in Bindungs-Assertions, Signierer signiert den Claim, Validator prüft Signatur und vergleicht die Bindungen; jede Änderung macht die Bindung ungültig | Lernen: Prüfschritte sind **Signatur + Bindung**, nie nur Signatur. Abgrenzen: Referenz-SDK |
| [Bernstein Content Credentials](https://docs.bernstein.run/en/latest/operations/content-credentials) | Lineage-Spine (signiert, Merkle-verkettet) wird per `credential emit` in ein C2PA-2.4-Manifest **projiziert**; ohne Lineage-Eintrag schlägt `emit` fehl statt ein leeres Zertifikat zu erfinden | Lernen: **Credential ist Projektion der Evidenz**, kein getrennter Claim. Abgrenzen: Governance-Produkt |
| [encypher-ai](https://github.com/encypherai/encypher-ai) | Metadaten unsichtbar in Text einbetten (Unicode-Variationsselektoren), C2PA-inspirierte Manifeste mit CBOR, Signatur zur Manipulationserkennung, funktioniert auch bei Streaming | Lernen: Herkunft kann **im Text selbst** reisen. Abgrenzen: AGPL, Wasserzeichen-Ansatz |
| [proofmark](https://github.com/marcelogdomingues/proofmark) | Signierte Assertions (`created`/`edited`/`aiGenerated`/`reviewed`) als W3C-VC an den Content-Hash gebunden; C2PA-Modell, aber als Sidecar offline und ohne Abhängigkeiten | Lernen: **mehrere Unterzeichner** am selben Byte-Stand (KI erzeugt, Mensch prüft). Abgrenzen: JS-Bibliothek |
| [SSL-Provenance-SDK](https://github.com/SSLcom/SSL-Provenance-SDK) | C2PA-Manifest mit `c2pa.created`-Aktion, `digitalSourceType: trainedAlgorithmicMedia`, `softwareAgent` mit Name, Version und Modellkennung | Lernen: **Modellkennung als Feld**, nicht als Freitext. Abgrenzen: Vendor-SDK |
| [sample-c2pa-text-provenance-bedrock](https://github.com/aws-samples/sample-c2pa-text-provenance-bedrock) | C2PA-2.0-Manifest mit `model_id`, `prompt_hash`, `content_hash`, `timestamp`, `user_id`, signiert per KMS (ECDSA P-256), Manifest neben dem Dokument gespeichert | Lernen: `prompt_hash` im Manifest — billig und wirksam. Abgrenzen: AWS-Demo |
| [sign-ai-media](https://github.com/f/sign-ai-media) | Kleines Node-Paket, das signierte C2PA-Manifeste an Bilder/Videos hängt und die Erzeugeridentität kontrollierbar macht, ohne sich als anderer Anbieter auszugeben | Lernen: Erzeugeridentität ist **wählbar und signiert**. Abgrenzen: Medien, nicht Text |

### 2.8 Zitat- und Grounding-Nachweis: jede Aussage an ihre Stelle gebunden

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Citebound](https://github.com/92kareeem/citebound) | Prüft jeden Satz gegen die zitierte Passage: Zitat muss existieren, Inhaltswörter über Schwelle, jede Zahl in der Evidenz, Polarität (Negation, Modalität, Vergleichsrichtung, Zeitordnung, Quantor) muss passen; repariert Verweise, entfernt Unbelegtes, verweigert Unprüfbares — deterministisch, ohne Modell | Lernen: **Polarität prüfen** („darf“ vs. „muss“) — daran scheitern reine Wortüberlappungen. Abgrenzen: Antworttexte, kein Entscheidungsprotokoll |
| [groundrails](https://github.com/stellarshenson/groundrails) | Deterministische Claim-Prüfung ohne LLM: sucht für jeden Satz die tragende Stelle, gibt Urteil, Konfidenz und **Zeichen-Offset** zurück; gleiche Eingabe, gleiches Urteil | Lernen: Offsets statt Seitenzahlen — nachprüfbar bis zum Byte. Abgrenzen: nur Klartext |
| [ProvenanceGuard](https://arxiv.org/abs/2606.18037) | Quellenbewusste Prüfung für MCP-Antworten: zerlegt in atomare Claims, leitet sie zu quellenspezifischer Evidenz, prüft Stützung per NLI **und** vergleicht die vom Modell behauptete with der tatsächlichen Quelle; repariert blockierte Antworten | Lernen: **behauptete Quelle vs. benutzte Quelle** getrennt prüfen. Abgrenzen: Medizin-Korpus als Testfeld |
| [grounding-verifier](https://github.com/ashyh123/grounding-verifier) | `POST /verify` liefert pro Claim `SUPPORTED`/`CONTRADICTED`/`UNSUPPORTED` mit Zitaten, deren Text **aus der Quelle neu abgeleitet** wird; Invarianten im Code: `UNSUPPORTED` trägt kein Zitat, jeder Offset passt byte-genau | Lernen: **Zitate nie vom Modell übernehmen**, immer aus der Quelle schneiden. Abgrenzen: Dienst mit optionalem LLM-Verifier |
| [sourcecheck](https://github.com/qwertymuzaffar/sourcecheck) | Löst jeden Zitatanker exakt, normalisiert oder unscharf auf, meldet Position und Offset, benotet Claims (`supported`/`partial`/`unsupported`/`uncited`) und prüft eine Abdeckungsschwelle als Pass/Fail | Lernen: Abdeckung als **Schwelle mit Pass/Fail** ist betreibbar. Abgrenzen: prüft Auffindbarkeit, nicht Wahrheit |
| [GroundingKit](https://github.com/rajatslakhina/grounding-kit) | Urteil pro Satz mit dem Quelletexspan, der ihn stützt; unterscheidet nicht gestützt von **widersprochen** und erfundene Zitate von falsch gelesenen; offline, deterministisch, Swift | Lernen: „widersprochen“ ist eine andere Klasse als „unbelegt“. Abgrenzen: iOS-Bibliothek |
| [AtomCite](https://arxiv.org/abs/2609.05802) | Prüft seitenbezogene Zitate in mehrseitigen Dokumenten: Claim zerlegen, gegen das **Bild der zitierten Seite** prüfen, deterministische Reparaturrichtlinie; eigener Benchmark mit 928 injizierten und 1.909 echten Fehlern | Lernen: Zitatprüfung braucht **Ground Truth mit echten Fehlern**. Abgrenzen: Dokumentbilder |
| [grounded-evals](https://github.com/amitpate/grounded-evals) | Drei Stufen: Claim-Extraktion (Rhetorik als „nicht prüfbar“ markiert), Marker-Auflösung (unauflösbare Marker bleiben sichtbar), Ausrichtung auf konkrete Spans mit rundlaufenden Offsets | Lernen: **Unauflösbares sichtbar lassen** statt still löschen. Abgrenzen: Eval-Werkzeug |
| [ledger (samarpassey)](https://github.com/samarpassey/ledger) | Claim-genaue Grounding-Auswertung: jeder Claim nur gegen den **selbst zitierten** Chunk geprüft, sechs reproduzierbare Stufen, Lauf ohne Schlüssel nachvollziehbar | Lernen: Prüfung nur gegen die zitierte Stelle verhindert „irgendwo steht es“. Abgrenzen: Namenskollision mit Runde-1-LEDGER, §4 |

### 2.9 Vorfall-Schemata: Fehler werden zu strukturierter Evidenz

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [agent-postmortems](https://github.com/swarmproof/agent-postmortems) | 181 belegte Datensätze (102 Vorfälle, 79 Gefahren) in einem Schema: Pflichtkern + optionaler Körper, `sources[]` mit erlaubten URL-Schemata, `confidence`, `status`, versionierte Taxonomie; ein Vorfall = eine Datei | Lernen: **Schema als Merge-Gate** — ein Vorfall ohne Quelle kommt nicht rein. Abgrenzen: fremde Vorfälle, nicht Isaacs eigener |
| [AIGO Incident Schema](https://docs.aigoframework.com/docs/incident-schema) | Maschinenlesbare Struktur für Vorfall, Untersuchung, Gegenmaßnahme, Evidenz, Governance-Folge und Abschluss | Lernen: Vorfallakte endet mit **Abschluss und Folge**, nicht mit Ursache. Abgrenzen: Framework-Doku |
| [ai-agent-incidents](https://github.com/basitalisandhu/ai-agent-incidents) | 88 schema-validierte JSON-Ereignisse, kodiert nach Rolle der KI (Waffe/Ziel/Fläche), Eingangskanal, **Autorität der KI**, Ausgangskanal, Schaden; Zuordnung zu OWASP und MITRE ATLAS | Lernen: „welche Autorität hatte die KI“ als Pflichtfeld. Abgrenzen: Sicherheitsdatenbank |
| [AgentDossier](https://github.com/Sushegaad/AgentDossier) | Register mit `ai_role`, `category` (Red-Team vs. Vorfall), MITRE-Taktik-Zuordnung als **analytische Abbildung, nicht Schuldzuweisung**, Timeline mit Evidenzstufe pro Zeile, `reviewer`/`checked_on` bis zur menschlichen Prüfung null | Lernen: Evidenzstufe **pro Zeile** der Timeline. Abgrenzen: Katalog fremder Fälle |
| [Agent Incident Registry (AIR)](https://air.enkryptai.com/data) | 582 quellenverlinkte Ereignisse, jedes mit abgerufenem Beleg und **wörtlichem Zitat**, statische JSON/JSONL/CSV-Dateien, JSON-Schema 2020-12, Atom-Feed | Lernen: wörtliches Zitat plus Permalink ist die billigste Belegform. Abgrenzen: Fremddaten |
| [Secure AI Agent Architecture — Incident Record](https://agent-axiom.github.io/agent-arch/en/appendix/incident-record-schema) | Verknüpft Vorfall mit Release-Disziplin: `bundle_id`, `change_id`, `rollout_wave`, `tool_principal`, `approval_id`, **`idempotency_key`**, `affected_surfaces` | Lernen: Idempotenzschlüssel neben `trace_id` — sonst ist „ein Schreibvorgang oder zwei“ nicht entscheidbar. Abgrenzen: Architektur-Anhang |
| [AI-Incident-Schema (arXiv 2501.17037)](https://arxiv.org/abs/2501.17037) | Vergleich von AIID und AIAAIC und Vorschlag eines standardisierten Feldsatzes; zeigt, welche Felder **keine** der beiden Datenbanken führt (Version, Schwere, Ursache, psychischer/reputativer Schaden) | Lernen: fehlende Felder sind der eigentliche Befund. Abgrenzen: Kritische Infrastruktur |
| [ai-operations-spec](https://github.com/DeepAgentLabs/ai-operations-spec) | Untersuchungsbericht mit `summary` inkl. Sicherheitsgrad, `evidence` mit quellenattributierten IDs, `findings`, Timeline („Reihenfolge allein begründet keine Kausalität“), `missing_evidence_items`, `recovery` mit Status und Evidenz | Lernen: **fehlende Evidenz explizit auflisten**, mit dem Hinweis, dass eine leere Liste keine Vollständigkeit garantiert. Abgrenzen: Spez-Entwurf |

**Zählung:** 2.1 = 9 · 2.2 = 6 · 2.3 = 9 · 2.4 = 7 · 2.5 = 6 · 2.6 = 10 · 2.7 = 8 · 2.8 = 9 · 2.9 = 8 → **72**.

---

## 3. Rangliste der Differentiator-Kandidaten

Acht Kandidaten aus den neuen Räumen. **Einer ist nicht widerlegt**, sieben sind widerlegt.
Reihenfolge: bester zuerst.

| Rang | Kandidat | Nächstes Marktprojekt | Urteil |
|---|---|---|---|
| 1 | **N1 — Wissenslücke belegen** („ich wusste X zum Zeitpunkt t nicht“) | [inspeximus](https://github.com/DanceNitra/inspeximus) | **dünn, nicht widerlegt** — Grenzen-Feld, aber kein Beleg über Abwesenheit von Wissen |
| 2 | **M1 — Löschbescheinigung fürs eigene Gedächtnis** | [inspeximus](https://github.com/DanceNitra/inspeximus) | **widerlegt** — Löschung inkl. abgeleiteter Inhalte, Rest-Scan, Zertifikat |
| 3 | **M6 — Herkunft bleibt nach Ableitung sichtbar** | [MemLineage](https://arxiv.org/abs/2605.14421) | **widerlegt** — „Derived-Untrusted“ erbt das Etikett |
| 4 | **M2 — Ausfuhr mit Vollständigkeitsbeweis** | [Portable Memory](https://github.com/MacPaw/portable-memory) | **widerlegt** — L2-Konformität verlangt Unerreichbarkeit über alle Wege |
| 5 | **M3 — Widerruf und Rücknahme in einem Vorgang** | [revoco](https://github.com/rsh1k/revoco) | **widerlegt** — Teilbaum widerrufen und zurückrollen, geübt am Canary |
| 6 | **M5 — Herkunft pro Satz** | [Citebound](https://github.com/92kareeem/citebound) | **widerlegt** — Claim gegen zitierte Passage, deterministisch |
| 7 | **M4 — Guardrail-Wirkung bescheinigen, an Regelversion gebunden** | [LLM Supply Chain Attestation](https://github.com/ogulcanaydogan/LLM-Supply-Chain-Attestation) | **widerlegt** — Eval-Attestierung an Prompt-/Korpus-Version |
| 8 | **M7 — Ruhe belegen** („in diesem Zeitraum geschah nichts“) | [AgentMem](https://github.com/AgentMem/agentmem) | **widerlegt** — Zertifikat über einen ganzen Zeitraum |

### N1 — Wissenslücke belegen (dünn, nicht widerlegt)

**Behauptung:** Isaac kann zu einer Entscheidung bescheinigen, **welches Wissen ihm zum
Entscheidungszeitpunkt fehlte** — nicht nur, welche Erinnerung er benutzte.

**Nächstes Marktprojekt:** [inspeximus](https://github.com/DanceNitra/inspeximus) liefert in
`provenance()` ein `limits`-Feld, „naming what none of it proves“, und
[Portable Memory](https://github.com/MacPaw/portable-memory) verlangt den Beweis, dass ein
gelöschter Eintrag über **jeden** Abrufweg unerreichbar ist. Dazu aus Runde 4
[Decision Trace Reconstructor](https://github.com/governance-evidence/decision-trace-reconstructor)
(„evidenced / partial / absent / opaque“) und [SMSR](https://arxiv.org/abs/2606.12703) mit dem
Unmöglichkeits-Satz für Verteidigungen ohne Herkunft.

**Warum die Kombination dort fehlt:** Alle vier beschreiben, **was im Datensatz steht oder
fehlt**. Keines bescheinigt, dass das System einen bestimmten Sachverhalt **nicht wusste** und
deshalb eine Entscheidung so ausfiel. Die Aussage „kein Eintrag zu X vorhanden“ ist schwächer
als „X war nicht im Kontext, und der Lauf hätte sich mit X anders verhalten“ — die zweite
Hälfte bräuchte eine Gegenprobe, die keines der Projekte mit der ersten verbindet.

**Warum sie kein Burggraben ist:** Der Nutzen ist punktuell („warum wusstest du das nicht?“),
der Aufwand hoch (Gegenprobe pro Entscheidung), und die Aussage ist innen gerichtet — kein
Dritter fragt danach. **Negativbefund meiner Suche, kein Beweis der Abwesenheit.**

### M1 — Löschbescheinigung fürs eigene Gedächtnis (**widerlegt**)

**Behauptung:** Der Besitzer löscht einen Fakt und erhält einen prüfbaren Beleg, dass er aus
allem verschwunden ist, was aus ihm abgeleitet wurde.

**Nächstes Marktprojekt:** [inspeximus](https://github.com/DanceNitra/inspeximus) — harte Löschung
„including the summaries that inherited it through lineage“, signierter inhaltsfreier Grabstein,
`erasure_certificate()` für Dritte prüfbar, `scan_residue()` liest die Bytes. Dazu
[Lethe](https://github.com/yerramsettysuchita/lethe) mit Verhaltensproben vor/nach und
[Attestari](https://github.com/attestari/attestari) mit Crypto-Shred und Zertifikat.

**Urteil: widerlegt.** Genau diese Kombination existiert dreifach, zweifach davon mit
Verhaltens- bzw. Rest-Prüfung.

### M6 — Herkunft bleibt nach Ableitung sichtbar (**widerlegt**)

**Behauptung:** Eine aus einer unsicheren Quelle abgeleitete Erinnerung behält ihre Herkunft,
und Isaacs Aktionen scheitern an dieser Kette.

**Nächstes Marktprojekt:** [MemLineage](https://arxiv.org/abs/2605.14421) (Etikett
„Derived-Untrusted“ verhindert das Feuern des Gatters für sensible Aktionen) und
[TMA-NM](https://arxiv.org/abs/2606.24322) (herkunftsgebundene Autorität, 0 % Erfolg bei
Laundering-Angriffen, TLA+-Modelle). Dazu [SAGE-Mem](https://github.com/AGAMPANDEYY/sage-mem)
(Evidenz vs. Überzeugung) und [OWASP Agent Memory Guard](https://github.com/OWASP/www-project-agent-memory-guard)
(`source_class` auf jedem Schreibvorgang).

**Urteil: widerlegt.** Das ist der Forschungsstand 2026, inklusive formaler Modelle.

### M2 — Ausfuhr mit Vollständigkeitsbeweis (**widerlegt**)

**Behauptung:** Der Besitzer nimmt alles mit und kann beweisen, dass nichts zurückblieb.

**Nächstes Marktprojekt:** [Portable Memory](https://github.com/MacPaw/portable-memory) macht
die Löschprüfung zur Zulassungsbedingung („prove a deleted item is unreachable via every
retrieval route“), [1F916](https://1f916.org/) erklärt den Export zum Protokollrecht,
[Lyntway](https://lyntway.com/portability) liefert Receipts, die ohne Anbieter prüfbar sind.

**Urteil: widerlegt.** Ausfuhr, Prüfbarkeit und Vollständigkeit sind als Standard formuliert.

### M3 — Widerruf und Rücknahme in einem Vorgang (**widerlegt**)

**Behauptung:** Wird eine Berechtigung entzogen, wird alles zurückgenommen, was unter ihr getan
wurde — mit Beleg.

**Nächstes Marktprojekt:** [revoco](https://github.com/rsh1k/revoco) — Rücknahme **vor** der
Aktion geplant, am Canary geübt, Teilbaum widerrufen und zurückgerollt, eine hash-verkettete
Kette über Autorität, Durchsetzung und Rücknahme; „unrecoverable blast radius“ als Kennzahl.
Dazu [agent-undo](https://github.com/AAH20/agent-undo) und [Toffoli](https://github.com/theo-ai-lab/toffoli).

**Urteil: widerlegt.** Die Verbindung von Autorität und Rücknahme ist dort ausdrücklich der Punkt.

### M5 — Herkunft pro Satz (**widerlegt**)

**Behauptung:** Jede Aussage trägt die exakte Stelle der Erinnerung, aus der sie stammt, und die
Bindung ist nachprüfbar statt behauptet.

**Nächstes Marktprojekt:** [Citebound](https://github.com/92kareeem/citebound) (deterministische
Prüfung inkl. Polarität, Reparatur, Verweigerung), [groundrails](https://github.com/stellarshenson/groundrails)
(Offsets, gleiches Urteil bei gleicher Eingabe) und
[grounding-verifier](https://github.com/ashyh123/grounding-verifier) (Zitate werden aus der Quelle
neu geschnitten, Invarianten im Code).

**Urteil: widerlegt.** Neun Systeme in dieser Runde decken den Raum.

### M4 — Guardrail-Wirkung bescheinigen, an die Regelversion gebunden (**widerlegt**)

**Behauptung:** Zu jeder Regelversion gibt es einen prüfbaren Beleg, dass ihre Prüfung wirkt —
mit gemessener Wirkung und Fehlalarm-Preis.

**Nächstes Marktprojekt:** [LLM Supply Chain Attestation](https://github.com/ogulcanaydogan/LLM-Supply-Chain-Attestation)
signiert Eval-Attestierungen, die „model quality was validated against specific prompt+corpus
versions“ belegen; [Gauntlet](https://github.com/JohnsonManuel/llm-guardrail-eval) liefert den
paarweisen Wirkungsnachweis pro Schicht mit McNemar und Fehlablehnungsrate;
[agent-redteam-benchmark](https://github.com/radeksixi/agent-redteam-benchmark) zeigt, dass
Selbstberichte von Prüfwerkzeugen 70–97 % Fehlalarme enthalten.

**Urteil: widerlegt.** Attestierung und Wirkungsmessung existieren; nur die Klammer „Isaacs Regel
+ Isaacs Messung + Isaacs Signatur“ fehlt — und das ist zu wenig für einen Kandidaten.

### M7 — Ruhe belegen (**widerlegt**)

**Behauptung:** Isaac kann bescheinigen, dass er in einem Zeitraum **nichts** getan hat.

**Nächstes Marktprojekt:** [AgentMem](https://github.com/AgentMem/agentmem) signiert ein
Zertifikat über einen ganzen Zeitraum (Zählungen, Kettenzustand, Digest der Seals), mit Notar-Zeitstempel.
Aus Runde 4 ergänzt [halo-record](https://github.com/bkuan001/halo-record), dass eine entfernte
Zeile nur als Stille erscheint.

**Urteil: widerlegt.** Zeitraum-Zertifikat plus Kettenprüfung deckt die Aussage ab.

### Was die Rangliste insgesamt sagt

1. **Acht neue Kandidaten, sieben widerlegt.** Der einzige offene (N1) ist klein, innen
   gerichtet und ohne belegten Bedarf.
2. **Der wertvollste Fund dieser Runde ist eine Regel, keine Funktion:** Prüfwerkzeuge, die
   sich selbst bewerten, sind unzuverlässig (70–97 % Fehlalarme im Red-Team-Benchmark). Isaac
   sollte eigene Prüfungen **fremd** messen lassen, nicht selbst.
3. **Die Mission bleibt beantwortet:** 380 Einträge, fünf Runden, keine Funktion, die es „so
   nicht gibt“. Die belastbare Aussage bleibt die aus Runde 3 §3 — Ort und Gegenstand der
   Bescheinigung, kein Burggraben.

---

## 4. Duplikate, Namenskollisionen und ausgeschlossene Quellen

| Eintrag | Status |
|---|---|
| [Lethe (bluetieroperations)](https://github.com/bluetieroperations-create/lethe) und [Lethe (yerramsettysuchita)](https://github.com/yerramsettysuchita/lethe) | **Namenskollision innerhalb dieser Runde** — beide gezählt: Datei-/Store-Löschung mit Zertifikat vs. Verhaltensproben auf einem Graph. |
| [ledger (samarpassey)](https://github.com/samarpassey/ledger) | **Namenskollision** mit Runde 1 „[LEDGER]“. Anderes Projekt (Claim-Grounding-Eval vs. Provenienz-Vokabular). Bei Zitaten immer mit Autor nennen. |
| [agent-undo (AAH20)](https://github.com/AAH20/agent-undo) | Eine zweite Version (`tathagat22/agent-undo`) lieferte HTTP 404 und wurde **ausgeschlossen**, nicht gezählt. |
| Pherix (`LukeyP02/Pherix`, 404), `g8e-ai/g8e` (404), `tathagat22/walkback` (404), ACM-Paper `10.1145/3806262.3806294` (403) | **Ausgeschlossen** — URL beim Abruf nicht erreichbar, also nicht belegt. Vier Kandidaten weniger; die Zahl im Kopf nennt nur geprüfte Einträge. |
| PoE, NovaFabric, AgentReplay, Dokimi, Principles Disciple, Mneme, memvara, halo-record, Skilly, SkillLedger, AgentPolis, CTE constitutional governance, Decision Trace Reconstructor | Runde 1–4 — hier nur als Vergleich in §3 genannt, **nicht** gezählt. |

---

## 5. Verifikation dieser Runde

**Gezählt:** 72 Zeilen in §2 (9 + 6 + 9 + 7 + 6 + 10 + 8 + 9 + 8). Jede Zeile hat genau eine
Projekt-URL; die Zahl im Kopf stimmt damit überein.

**URLs geprüft:** alle 72 vor dem Commit per HTTP-Abruf getestet — **72 × HTTP 200**. Fünf
Kandidaten fielen durch (viermal 404, einmal 403) und wurden entfernt, nicht umformuliert.

**Negativliste geprüft:** Namen und URLs aller vier Vorrunden extrahiert (307 Namen, 323 URLs)
und per Schnittmenge verglichen: **keine** gemeinsame URL. Namensgleichheit nur bei `ledger`
und `lethe`, beide in §4 markiert und verschieden.

**Nicht geprüft:** Laufzeitverhalten der Projekte (nur README, Doku, Spezifikation oder Abstract
gelesen); Sternzahlen und Aktivität; Lizenzen; ob die Papiere Code veröffentlicht haben. Die
Erfolgszahlen (z. B. „0,004 Aufnahmequote“, „95 % weniger Angriffserfolg“) sind **Zitate der
Quellen**, nicht von mir nachgemessen.

**Nicht geändert:** kein Code, keine Runtime, keine Verfassung. `decision_trace.py` und
`audit.py` blieben unberührt (P2 weiter offen).

---

## 6. Offene Entscheidung (unverändert)

Diese Runde hat **keine** neue Freigabe erzeugt und **keine** erteilt. Offen bleibt allein:

**Wird P2 (`decision_trace.py` + `audit.py`: Warrant-Feld, Hash-Kette, `verify_chain()`)
gebaut — als Korrektheits- und Audit-Gewinn, ohne Neuheitsanspruch?**

Falls ja, kommen aus dieser Runde vier belegte, kleine Ergänzungen dazu (ohne die Zusage zu ändern):

1. **Herkunftsklasse pro Erinnerung** (OWASP Agent Memory Guard, SAGE-Mem): `external_tool`,
   `user_input`, `agent_authored`, `system` — Isaacs Erinnerungen tragen das heute nicht.
2. **Evidenz getrennt von Überzeugung** (SAGE-Mem): Beobachtung darf gespeichert werden, ohne
   sofort als Wahrheit zu gelten.
3. **Löschung mit Rest-Scan** (inspeximus, mentedb): nach dem Löschen die Bytes prüfen, nicht
   dem Rückgabewert glauben.
4. **Eigene Prüfungen fremd messen** (agent-redteam-benchmark): Selbstberichte von Prüfern sind
   zu 70–97 % Fehlalarme.

Wenn P2 nicht freigegeben wird, ist der Research-Teil dieser Mission mit Runde 5 abgeschlossen:
380 Einträge, fünf Runden, eine Antwort. Eine Runde 6 mit derselben Frage würde wiederholen, was
Runde 3–5 belegt haben.

