# Isaac — Tiefenanalyse Runde 4 (2026-12-02)

**Auftrag:** ≥50 Projekte, die in Runde 1 (83), Runde 2 (95) und Runde 3 (53) **nicht** vorkamen,
gegen die Frage prüfen: *Stützt oder untergräbt das Isaacs Einzigartigkeit?* Schwerpunkt:
Auditierbarkeit/Provenienz, Zertifikate, Replay, Entscheidungs-Traces, Agenten-Governance,
Skill-/Tool-Märkte.

**Status:** Research-Artefakt. **Keine** Runtime-, Verfassungs- oder Code-Änderung.
Die offene Freigabe P2 (`decision_trace.py` + `audit.py`) wurde **nicht** angefasst.

**Umfang:** **77 analysierte Projekte**, alle in dieser Runde neu, jedes mit auflösbarer URL
(HTTP 200 am 2026-12-02 geprüft), keines in den Vorrunden geführt.

**Vorrunden:** [`Runde 1`](deep-analysis-2026-11-30.md) · [`Runde 2`](deep-analysis-2026-11-30-round2.md) · [`Runde 3`](deep-analysis-2026-12-01-round3.md)

**Ausgangslage, die nicht neu aufgerollt wird:** Runde 3 hat die letzte Positionierungs-These
(Hash-Kette über die eigene Aufzeichnung **plus Replay-Zertifikat**) widerlegt — durch PoE,
NovaFabric, AgentReplay, CertPro, Reconciler. Diese Runde baut sie **nicht** als „neu" wieder
auf. Sie sucht stattdessen die Fläche ab, die nach Runde 3 übrig war: die *Kombinationen*
(Konstitution + Evidenz, Regel-Lebenszyklus, Erinnerung unter Widerspruch, Skill-Vertrag,
Besitzer als Prüfer) und prüft, ob eine davon noch unbelegt ist.

---

## 0. Suchfelder dieser Runde

| Feld | Warum | Ergebnis |
|------|-------|----------|
| Runtime-Governance-Gates | Ist „Tool-Call wird vor Ausführung geprüft" noch offen? | 10 Systeme — **vollständig besetzt**, inkl. Receipt für `DENY` |
| Audit/Provenienz-Bibliotheken | Ist „hash-verkettet + Merkle + signiert" noch offen? | 10 Systeme — **vollständig besetzt**, inkl. Grenzen-Dokumentation |
| Skill-/Tool-Märkte | Ist „signierte, prüfbare Skills" offen? | 9 Systeme — **besetzt**, inkl. Widerruf und Runtime-Proxy |
| Agenten-Identität/Delegation | Ist „wer hat das erlaubt" offen? | 10 Systeme + IETF-Draft — **besetzt** |
| Entscheidungs-Traces & Standards | Ist „Entscheidung mit Evidenz protokollieren" offen? | 9 Systeme/Standards — **besetzt** |
| Verfassung & Selbständerung | Ist „Verfassung, die sich selbst prüft und ändert" offen? | 6 Systeme — **nur als Kombination dünn** (K1, K6) |
| Regel-Wirksamkeit & Änderungsrisiko | Ist „Regel wird gegen Replay geprüft und ausgemustert" offen? | 5 Systeme — **widerlegt P1/P3-Rest** (K2) |
| Erinnerung unter Widerspruch | Ist „Widerspruch behalten und belegen" offen? | 9 Systeme — **widerlegt** (K3) |
| Persönliche Kernel (lokal, ein Besitzer) | Gibt es Isaacs Bauform schon? | 8 Systeme — **Bauform existiert mehrfach** |
| Evidenz-Ebene mit Gegenprobe | Ist „Änderung vor Ausführung gegenprüfen" offen? | 1 System — **gebaut** (OPA-Bundle-Substitution) |

**Wichtig:** Diese Runde sollte die *letzte* Lücke finden. Sie hat keine gefunden, die als
Funktion trägt. Sie hat aber zwei Kombinationen gefunden, die **niemand als Ganzes** baut
(§3, K1 und K6) — beide sind Zweck-Kombinationen, keine Burggräben.

---

## 1. Befund vorab: die Fläche ist zu, nicht nur einzelne Bausteine

Runde 3 endete mit: „die Fähigkeit ist weg, es bleibt die Deployment-Eigenschaft lokal". Runde 4
zeigt, dass auch die **Bauform** „lokal, ein Besitzer, Regeln, Gedächtnis, Gate" mehrfach
existiert: [agentbox](https://github.com/fstubner/agentbox) (Haushalt, Erinnerung mit Review vor
dem Speichern), [jarvis-os](https://github.com/1AngelMicka/jarvis-os) (Erinnerung mit
Datenschutzstufen, `SKILL.md`-Import erst nach Review nutzbar, gefährliche Fähigkeiten bis zur
Freigabe gesperrt, Fingerprint bei jeder Nutzung), [octorato](https://github.com/CarlosCaPe/octorato)
(„jede Regel hängt an einer automatischen Prüfung; eine Regel ohne Prüfung zählt nicht"),
[LawClaw](https://github.com/nghiahsgs/LawClaw) (Verfassung + Gesetze + Vor-Gerichtsbarkeit),
[principles](https://github.com/csuzngjh/principles) (Eigentümer-genehmigte Prinzipien, die
„Evidenz, Replay und Review" überleben müssen), [PersonalClaw](https://github.com/PersonalClaw/PersonalClaw)
(Ereignis-Log mit HMAC, das einen **geänderten**, aber keinen **gelöschten** Eintrag erkennt).

Drei Befunde sind für Isaac unangenehm und werden hier nicht geglättet:

1. **Der Regel-Lebenszyklus mit Replay ist gebaut.** [intel/dokimi](https://github.com/intel/dokimi)
   führt ein *Rule Ledger*: pro Regel die Wette, die Fälle, die sie verhindern soll, und das Datum
   der letzten Bestätigung; `repo compare --ledger` prüft die Wette **nur an diesen Fällen** und
   gibt ein Urteil. Dazu [arXiv 2610.32578](https://arxiv.org/abs/2610.32578): 118 Fehler-Ledger,
   fünf Fehler per Counterfactual-Replay in Git-Klons nachgespielt — „lessons can outlive their
   failures", Regeln brauchen ein Re-Test-Datum.
2. **Der Widerspruch im Gedächtnis ist gebaut, mit Replay pro Überzeugung.**
   [Mneme](https://github.com/BrettNye/Mneme) hält eine append-only Behauptungsliste; jede
   servierte Überzeugung ist „bit-for-bit replayable" und der Replay sagt `exact` oder benennt die
   Abweichung. [memvara](https://github.com/memvara/memvara) löst Widersprüche deterministisch über
   Kardinalität und liefert mit `why()` die Quelle.
3. **„Bescheinigung, dass die eigene Regel etwas bewirkt hat" ist als Produkt da.**
   [Principles Disciple](https://github.com/csuzngjh/principles) verbietet ausdrücklich, dass ein
   Prinzip „aktiv wird, weil es gut klingt": es muss „Evidenz, Replay und Betreiber-Review"
   überleben, und es gibt Verhaltens-Regressionstests vor der Aktivierung.

**Konsequenz für die Mission:** Nach 308 Einträgen (83 + 95 + 53 + 77) ist die Antwort auf
„Funktionen, die es so nicht gibt" weiterhin **nein**. Neu in dieser Runde ist die Präzision:
selbst die *Zweck*-Kombinationen, die Runde 3 noch als „dünn" führte, sind bis auf zwei
zerlegt (K2, K3, K4, K5 in §3).

---

## 2. Projekt-Inventar — 77 neue Einträge

77 paarweise verschiedene Einträge, geprüft gegen die 230 Namen und 246 URLs der Vorrunden
(Schnittmenge leer; Namenskollisionen in §4 markiert). Spalte 3 sagt, was Isaac daraus lernen
kann oder wovon er sich abgrenzen muss.

### 2.1 Runtime-Governance: der Gate ist Commodity

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [CPEX](https://github.com/contextforge-org/cpex) | Deterministischer Referenz-Monitor zwischen Agent und jeder Fähigkeit (Tools, Prompts, Ressourcen, Inferenz-Provider, A2A); feste Reihenfolge Identität → Policy → Delegation → Redaktion → IFC → Audit; Zustand, den das Modell nicht sieht | Lernen: **eine** feste Pipeline-Reihenfolge statt verteilter Checks. Abgrenzen: Isaacs Gate ist modellnah, nicht Referenz-Monitor — kein Alleinstellungsmerkmal |
| [CAGE (Google)](https://github.com/google/cybernetic-agent-governance-engine) | Jede Aktion braucht ein einmaliges, asymmetrisch signiertes Routing-Siegel; `DENY`/`DEFER`/`REQUIRE_APPROVAL` landen im **selben** hash-verketteten Evidenzstrom wie `ALLOW`; im Blocking-Modus keine Antwort ohne committeten Record | Lernen: **Ablehnung ist Evidenz, nicht Leerstelle** — das fehlt Isaac heute. Abgrenzen: Control Plane für fremde Agenten, nicht eigener Kernel |
| [Varden](https://github.com/markndg/varden) | Erzwingt Policy vor Ausführung über Tools, HTTP, Dateien, Subprozesse, MCP, Browser; verfolgt **Provenienz und Autorität** und berechnet vorab, welche gefährlichen Fähigkeiten erreichbar werden | Lernen: „was wird erreichbar, wenn ich erlaube" als Vorab-Frage. Abgrenzen: Security-Produkt mit eigener Policy-Sprache |
| [Cohorte guardrails](https://github.com/Cohorte-ai/guardrails) | YAML-Policy, vier Ausgänge (`allow`/`deny`/`require_approval`/`redact`), ~5 µs, kein LLM im Hot Path; Tool deklariert read/write/send, Session-Flow-Kontrolle nach unvertrauenswürdigem Lesen | Lernen: Fähigkeits-Deklaration pro Tool als Daten. Abgrenzen: Regelwerk-Stil hat Isaac schon |
| [Aegisora](https://github.com/aegisora-ai/aegisora) | `ALLOW`/`BLOCK`/`ESCALATE` vor jedem Tool-Call, Approval-Registry, Audit-Evidenz; MIT | Lernen: Eskalation als dritter Ausgang. Abgrenzen: reine Runtime-Schicht |
| [Microsoft Agent Governance Toolkit](https://github.com/microsoft/Agent-Governance-Toolkit) | Policy-Engine (YAML/OPA/Cedar) + Zero-Trust-Identität (SPIFFE/DID/mTLS) + tamper-evident Audit + Decision Record; beansprucht OWASP Agentic Top 10 | Lernen: Decision Record als eigenes Objekt. Abgrenzen: Enterprise-Zuschnitt |
| [AEGIS (Justin0504)](https://github.com/Justin0504/Aegis) | 5-stufige Pipeline (Classify → Anomaly → Evaluate → Match-DSL → Decide); erlaubte Aufrufe landen signiert und hash-verkettet in einem RFC-6962-Merkle-Log; Anomalie gegen die eigene Historie | Lernen: Stufe „Anomalie gegen eigene Historie" ist billig und nützlich. Abgrenzen: Gateway-Produkt |
| [OpenGuardrail (Alibaba)](https://github.com/alibaba/open-guardrail) | Evidenz-basiertes Admittanz-Gate: Agent führt deklarierte Prüfungen aus und reicht **strukturierte Evidenz** ein; Gate gibt `ALLOW`/`DENY` mit **Gültigkeitsfenster**, das Ausführungswerkzeug prüft die Entscheidung erneut | Lernen: Entscheidung mit Ablaufzeit (Anti-Replay einer Freigabe). Abgrenzen: v1alpha1, Spec-zentriert |
| [agent-policy-engine](https://github.com/Princeu3/agent-policy-engine) | `allow`/`deny`/`quarantine` pro Tool-Call, Ausgabenlimits, Allowlists, Pfadschutz, Rate-Limits, Autoritätsstufen; TypeScript ohne Laufzeit-Abhängigkeiten | Lernen: `quarantine` als eigener Zustand. Abgrenzen: reine Bibliothek |
| [Lelu](https://github.com/lelu-ai/lelu) | Vier Entscheidungen (`allow`/`deny`/`human_review`/`compute`), Genehmigung **an den geprüften Aufruf gebunden**, signiertes hash-verkettetes Audit, Hinweise (Prompt-Injection, Konfidenz, Anomalie) dürfen nur **strenger** machen | Lernen: „Hinweise dürfen nur verschärfen, nie lockern" — saubere Regel. Abgrenzen: HTTP-Dienst neben der Policy-Engine |

### 2.2 Audit- und Provenienz-Bibliotheken: Kette + Merkle + Signatur ist Commodity

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [halo-record](https://github.com/bkuan001/halo-record) | Hash-verkettete „Runtime Records“, als HTML-Report, der die Kette **im Browser des Lesers** nachrechnet; Prüfpunkt (Checkpoint) trägt die Beweislast; `LIMITS.md` sagt offen: Kette ist tamper-evident „gegen alle außer dem Betreiber des Recorders“, Einträge sind **nicht** signiert, Policy ist **nur bewertend**, nie erzwingend | Lernen: **Grenzen mitliefern** ist stärker als das Zertifikat. Genau die Sorte Ehrlichkeit, die Isaac in `docs/` braucht. Abgrenzen: keine Enforcement-Schicht, kein Gedächtnis |
| [AgentLedger (substrateagnostic)](https://github.com/substrateagnostic/agentledger) | SHA-256-Kette über Modell-/Tool-/Entscheidungs-/Approval-Einträge, Session-Merkleroot, Ed25519-Signatur, RFC-8785-Kanonisierung, Agenten-Identität als Schlüssel statt String; Referenzimplementierung eines „Agent Evidence Record“-Drafts | Lernen: **Kanonisierung vor dem Hashen** — sonst ist der Beweis nicht reproduzierbar. Abgrenzen: das ist P2 als Fremdbibliothek |
| [AgentLedger (cluthrv)](https://github.com/cluthrv/agentledger) | SHA-256-Kette + Merkletree + „Session Sealing“; README sagt selbst: erkennt Änderungen nach dem Versiegeln, **beweist aber nicht**, dass jede Aktion aufgezeichnet wurde | Lernen: Vollständigkeit ist die ehrliche Restlücke. Abgrenzen: reine Audit-Bibliothek, zweiter Namensträger |
| [incident-ledger](https://github.com/MaqAnquor/incident-ledger) | Append-only SQLite-Evidenzlog, drei Eigenschaften im Code (Gleichzeitigkeit, Tamper-Evidenz, Vollständigkeit), RFC-6962-Checkpoints, deterministisches Replay; **reine stdlib** | Lernen: Isaacs `audit.py` könnte dieselbe Form haben (stdlib, SQLite, keine Abhängigkeit). Abgrenzen: „wir haben Logs“ ≠ Evidenz ist dort schon gelöst |
| [Verifiable AI Output Ledger (VAOL)](https://github.com/ogulcanaydogan/Verifiable-AI-Output-Ledger) | DSSE-Umschläge, RFC-6962-Merkle-Beweise, OPA/Rego zum Entscheidungszeitpunkt, JWT-Mandanten, Datenschutzmodi (nur Hashes / verschlüsselt / Klartext) | Lernen: **Datenschutzmodus pro Eintrag** ist für einen persönlichen Kernel Pflicht, nicht Option. Abgrenzen: Server-Produkt |
| [agenttrace (yfwmaniish)](https://github.com/yfwmaniish/agenttrace) | Inhalts-Hash pro Span, `chainHash = H(contentHash + prev.chainHash)`, Ed25519 pro Eintrag, Genesis-Hash, Export auf ISO/IEC 42001, ISO 27001, NIST AI RMF | Lernen: Compliance-Mapping als Export, nicht als Kern. Abgrenzen: **Namenskollision** mit Runde 1 und 3 (§4) |
| [agent-action-provenance](https://github.com/kogunlowo123/agent-action-provenance) | W3C-PROV-JSON pro Aktion (decide/authorize/act, `wasAttributedTo`, `actedOnBehalfOf`), Governance-Checks („ohne Autorisierung ausgeführt“), RFC-6962-Log mit Inclusion-/Consistency-Proofs, Offline-Bundles, WORM-Archiv | Lernen: **Delegationskette im PROV-Graph** statt im Freitext. Abgrenzen: Enterprise-Provenienz, kein Kernel |
| [ClearAgent](https://github.com/Sanjaayyy7/clearagent) | Append-only PostgreSQL mit SHA-256-Kette (Trigger verbietet Update/Delete), Human-Review-Ereignisse ebenfalls append-only, Integritäts-Endpunkt rechnet Merkleroot neu; EU-AI-Act Art. 12/14/19 | Lernen: **Review-Handlungen selbst unveränderlich** protokollieren. Abgrenzen: bewusst schmal („verifies and records“) |
| [gate-oc-audit](https://github.com/Constellation-Labs/gate-oc-audit) | SQLite + SHA-256-Kette, **Sparse Merkle Tree mit Dual-Hash** (roh + zensiert) für datenschutzfreundliche Prüfung; protokolliert auch „Hook nicht installierbar“ als Ereignis | Lernen: **Lücken als Ereignis aufzeichnen** — „wir konnten nicht auditieren“ ist ein Datensatz, keine Konsolenwarnung. Abgrenzen: Coding-Agent-Plugin |
| [agent-audit (OmBhandwaldar)](https://github.com/OmBhandwaldar/agent-audit) | Entscheidung + Reasoning-Trace verschlüsselt (AES-GCM) auf IPFS, Policy-Check im Smart Contract, „Compliance Receipt“ nur bei bestandenen Checks, Merkle-Anker on-chain | Lernen: Receipt als **Bedingung**, nicht als Beigabe. Abgrenzen: Chain-/IPFS-Abhängigkeit widerspricht Isaacs lokalem Anspruch |

### 2.3 Skill-/Tool-Märkte: signierte Skills sind gelöst

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Dossier](https://github.com/imboard-ai/ai-dossier) | Skill = Datei mit SHA-256 + Ed25519 im Kopf; `verify` prüft vor der Aktion, Version pinnbar; Registry; sagt selbst: „proves integrity and origin; it does not prevent prompt injection“ | Lernen: Signatur + Version als **Dateikopf** ist billiger als eine Registry. Abgrenzen: genau Isaacs `skills.py`-Bedarf — aber als Standard existent |
| [smithmark](https://github.com/sns45/smithmark) | „Maker’s Mark“: Capability-Manifest für MCP-Server und `SKILL.md`-Bundles (Tools, Netzzugriff, Dateisystem, Exec, Env), Sigstore-Keyless (Fulcio + Rekor), prüfbar mit `cosign` | Lernen: **Fähigkeitsmanifest getrennt von der Implementierung**. Abgrenzen: Tool-Supply-Chain, nicht persönlicher Kernel |
| [skilltrust](https://github.com/random1st/skilltrust) | Notarisierung + **Widerruf** für Agent-Skills; nur signierte Plugins aus dem Marktplatz zählen, persönliche Skills werden bewusst ignoriert; `sync` stellt veränderte Bytes wieder her | Lernen: Widerruf und Wiederherstellung sind Teil des Vertrags. Abgrenzen: Claude-Code-Ökosystem |
| [Signet (therandomsecurityguy)](https://github.com/therandomsecurityguy/signet) | Graph-first-Registry: dauerhafte `AGENT`/`SKILL`-Identität getrennt von unveränderlichen `VERSION`-Schnappschüssen; fünf Validierungsschichten (SHACL, Ontologie, LLM-Analyse, Mensch); PROV-O mit Audit-Replay | Lernen: **Identität ≠ Schnappschuss** — Isaacs `Skill.version` ist zu flach. Abgrenzen: Organisations-Governance |
| [Skill Provenance](https://github.com/snapsynapse/skill-provenance) | Version + SHA-256-Integrität + Drift-Erkennung über Ordner, Registries, Plattformen; Befund: 66 von 1.210 Skill-Textänderungen hatten **keine** Versionsbewegung | Lernen: stille Änderung ohne Versionssprung ist der Normalfall. Abgrenzen: reine Provenienz |
| [SkillLedger](https://github.com/skillledger/skillledger) | Inhaltsadressierte, signierte Skill-Artefakte mit SLSA L3, Sigstore, Tessera-Log, OPA-Fähigkeitspolicy, **Runtime-Proxy** gegen Exfiltration; nennt CVE-2026-25253 (341 von 2.857 Skills ersetzt) | Lernen: Installation und Laufzeit getrennt absichern. Abgrenzen: ganze Toolchain existiert |
| [skill-trust](https://github.com/cooktheryan/skill-trust) | Deterministisches Manifest, Sigstore-Keyless oder ECDSA-P-256, Policy auf Publisher/Repo/Workflow/Ref/Digest, **Blockieren des Ladens** bei Fehlschlag | Lernen: Vertrauensentscheidung als Policy, nicht als Ja/Nein im Code. Abgrenzen: Signatur-Werkzeug |
| [skilly](https://github.com/scalefocus/skilly) | Selbst gehostete Registry für `SKILL.md`, Entra-ID-Identität, zweistufige Prüfung (automatisch + Admin), externe Skills auf unveränderlichem Ref gespiegelt, Drift-Nachprüfung | Lernen: **Pinning + Drift-Nachprüfung** ist die Praxis, die Isaac fehlt. Abgrenzen: Enterprise-Registry mit zentralem IdP |
| [Chainguard Agent Skills](https://www.chainguard.dev/docs/chainguard/agent-skills/verifying-skills) | Hersteller signiert jede veröffentlichte Skill als `SKILLS`-Identität der Organisation, Sigstore-Bundle am Digest, Prüfung mit `chainctl skills verify` oder `cosign` | Lernen: Verifikation als **ein Befehl** für den Nutzer. Abgrenzen: Vendor-Doku, kein OSS-Projekt |

### 2.4 Agenten-Identität und Delegation: „wer hat das erlaubt“ ist gelöst

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Agent Passport System](https://github.com/agent-passport-system/agent-passport-system) | Kryptografische Agenten-Identität, eingegrenzte Delegation, Gateway ist „Richter und Ausführer“: außerhalb des Mandats wird **vor** Ausführung verweigert; jeder Entscheid (auch Verweigerung) erzeugt einen signierten Receipt; `OPEN_PROBLEMS.md` | Lernen: **auch die Ablehnung quittieren**. Abgrenzen: Protokoll für Organisationen, nicht für einen Besitzer |
| [agentpassport (ceavinrufus)](https://github.com/ceavinrufus/agentpassport) | `did:key` pro Agent, jeder Delegationsschritt ein JWT, Scope darf nur schmaler werden; `Agent.handle` prüft Kette und Scope **vor** dem Handler | Lernen: Kette vor Aktion prüfen, nicht danach. Abgrenzen: reine Auth-Bibliothek |
| [AgentIDP](https://github.com/agentidp/agentidp) | Registry-signierte, kurzlebige Token an den Agentenschlüssel gebunden (`cnf.jkt`), Delegations-Hops als JWS, Widerruf prüfbar; gebaut neben RFC 8693/9449 | Lernen: Kurzlebigkeit statt Widerrufslogik als Default. Abgrenzen: zentrale Registry |
| [agent-authority](https://github.com/novaai0401-ui/agent-authority) | Biscuit-artige Capability-Token: Block 0 vom Issuer signiert, jeder weitere Block schmalert; effektive Autorität = Schnittmenge aller Blöcke; offline mit öffentlichem Schlüssel prüfbar | Lernen: **Schnittmenge** ist die richtige Semantik (Besitzer ∩ Agent). Abgrenzen: Token-Layer ohne Kernel |
| [HelixID](https://github.com/helixid/helixid) | Zwei-Issuer-Modell: `Agent-Authority VC` (Obergrenze) und `Delegated Grant VC` (was der Nutzer freigab); Autorität ist die Schnittmenge; Schlüssel verlassen den Agentenprozess nicht | Lernen: **zwei Papiere, zwei Urheber** — sauberer als ein Mandat. Abgrenzen: Dienst, nicht lokal |
| [AIP](https://github.com/sunilp/aip) | IETF-Draft: Ed25519 pro Agent, `X-AIP-Token` für MCP, kompakt (JWT) oder verkettet (Biscuit), jede Delegation schmalert | Lernen: Header-Format, das jeder MCP-Server prüfen kann. Abgrenzen: Spezifikation ohne Laufzeit |
| [Agent Passport (Cubitrek)](https://github.com/Cubitrek/agent-passport) | Eine signierte JSON-Datei unter `/.well-known/agent-passport.json`: für wen, was er darf, wie viel er zusagen darf, wann ein Mensch übernimmt, **wo der Audit-Trail liegt**; Schlüssel in DNS | Lernen: „wo liegt der Beweis“ als Feld im Manifest. Abgrenzen: zwischenbetrieblich, nicht persönlich |
| [Agent Manifest](https://github.com/agent-manifest/agent-manifest) | Deklarative Fläche (Identität, Autonomiegrad, Tool-Umfang, Datenzusagen, Übersichts-Bedingungen); sagt ausdrücklich: erzwingt nichts, zertifiziert nichts, bewertet nichts | Lernen: klare Trennung Deklaration/Durchsetzung. Abgrenzen: reine Selbstauskunft |
| [agentauth](https://github.com/Algo-Vision404/agentauth) | Macaroon-Kette (`sig_i = HMAC(sig_{i-1}, entry_i)`), Caveats **und** Delegationsrekorde in derselben Kette, prüfbar ohne Root-Schlüssel | Lernen: Delegationsrekord im selben Beweis wie die Einschränkung. Abgrenzen: MCP-Token-Schicht |
| [Signet (Prismer-AI)](https://github.com/Prismer-AI/signet) | Jeder Tool-Call als signierter Receipt, `intent_hash` verhindert Wiederverwendung auf andere Aktion, `trace_id`/`parent_receipt_id` verketten Schritte, Policy-Attestation, Widerruf, Proxy für beliebige MCP-Server | Lernen: Receipt an **Intent-Hash** binden, sonst ist er wiederverwendbar. Abgrenzen: Namenskollision mit Signet (2.3), §4 |

### 2.5 Entscheidungs-Traces: es gibt schon Schemata und Standards

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [AIDR (AI Decision Records)](https://github.com/snapsynapse/aidr) | Eine Markdown-Datei pro folgenschwerer Entscheidung: Kontext, **eine** entscheidbare Frage, unabhängige Positionen, festgehaltener Widerspruch, menschliche Schlichtung; überlebt Werkzeugwechsel | Lernen: **Widerspruch als Pflichtfeld**, nicht als Randnotiz. Abgrenzen: statisches Dokument, keine Laufzeit |
| [Decision Trace (logicoflife)](https://github.com/logicoflife/decision-trace) | Append-only-Ledger der *Begründung*: Entscheidungen, Evidenz, Policy-Checks, Ergebnisse als abfragbarer Graph; Ereignisverträge als stabil erklärt | Lernen: Begründung als eigenes Objekt mit Schema. Abgrenzen: Namenskollision mit Isaacs `decision_trace.py` — Vorsicht bei Zitaten |
| [corpus](https://github.com/kontourai/corpus) | Entscheidungsrekorde als Markdown mit YAML-Kopf: `status`, `subject`, `decided`, **nicht-leere Evidenzliste** `{kind, ref}`, `supersedes`/`merged_into`; `decisions check` prüft das Index | Lernen: **Evidenzliste darf nicht leer sein** ist eine billige, harte Regel. Abgrenzen: Repo-Werkzeug, kein Agent |
| [Decision Provenance Standard](https://decisionprovenancestandard.org/) | Vier Bausteine: Charter (was gilt, wer besitzt, **was öffnet neu**), zwei Modi (Mensch schreibt/KI prüft vs. umgekehrt), menschliche Signatur + Versiegelung, drei selbstdeklarierte Konformitätsstufen | Lernen: „was öffnet die Entscheidung wieder“ als Pflichtfeld. Abgrenzen: Selbstdeklaration, keine Zertifizierung |
| [ODS-Spezifikation](https://github.com/ODS-Foundation/ods-specification) | `DECISION`-Record mit `model_version`, `policy_hash`, `confidence`, `uncertainty_score`, `rationale`, **Counterfactuals mit Regret**, Governance-Block | Lernen: Counterfactual + Regret mitprotokollieren, auch wenn nichts passiert. Abgrenzen: Finanzprofil, schwere Schema |
| [Agent Decision Protocol](https://github.com/OpenAgentGovernance/agent-decision-protocol) | Trace-Event-Schema: `event_type` (inkl. `self_modification`, `escalation`, `policy_violation`, `anomaly`), `decision.type` D1–D4, `risk_level`, **`reversibility`**, `parent_trace_id` | Lernen: `self_modification` als eigener Ereignistyp — genau Isaacs Fall. Abgrenzen: Spezifikation, keine Implementierung |
| [agentegrity](https://github.com/Cogensec/agentegrity) | Normative Eigenschaft „Decision Provenance“: pro Entscheidungsgrenze ein signierter, hash-verketteter `DecisionRecord` **vor** der Ausführung, der Kandidatenaktion an beobachtete Eingaben bindet; `Evidence(decision)` verknüpft später das Urteil | Lernen: Entscheidungen an **Grenzen** (pre_tool_use, stop, subagent_start) definieren. Abgrenzen: Spez-Baum ohne Laufzeit |
| [ContextOS Decision Record](https://contextosai.com/docs/implementation/decision-record) | Neun Feldgruppen (Identität, Akteur, Subjekt, Eingaben, Ausgaben, Evidenz, Policy, Approvals, Controls) und sechs Zustände inkl. `DEFERRED`/`ESCALATED` | Lernen: **Controls als Feld** (welche Redaktion galt zum Zeitpunkt). Abgrenzen: Produktdoku |
| [Decision Trace Reconstructor](https://github.com/governance-evidence/decision-trace-reconstructor) | Nachträgliche Rekonstruierbarkeit: Matrix pro Eigenschaft `evidenced` / `partial` / `absent` / `opaque`, ohne synthetische Begründung zu erfinden | Lernen: **Rekonstruierbarkeit prüfen statt Nacherzählung**. Abgrenzen: Analysewerkzeug, kein Runtime-Anteil |

### 2.6 Verfassung und Selbständerung: der nächste Nachbar zu Isaacs Kern

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [agent-constitution (Gamferno)](https://github.com/Gamferno/agent-constitution) | Der Agent schlägt Verfassungsänderungen als GitHub-PR vor, aber erst nach sechs Gates: Spezifizität, Erzwingbarkeit, Struktur, Einzigartigkeit (<70 % Ähnlichkeit), Konfliktfreiheit, **keine Ähnlichkeit zu früher abgelehnten Vorschlägen** | Lernen: `rejection-learning` als Gate — abgelehnte Vorschläge sind Evidenz. Abgrenzen: Namenskollision, PR-Workflow |
| [constitutional-agent-governance](https://github.com/CognitiveThoughtEngine/constitutional-agent-governance) | Sechs Gates, 12 harte Constraints, Risiko über die **Trajektorie** (Agenten, die jedes Gate einzeln passieren, aber kumulativ Risiko aufbauen); Änderungen brauchen Ratifizierung mit Gewaltentrennung, Autoritätsstufen, Schutz der letzten Autorität | Lernen: **Ratifizierung mit getrennten Rollen** und „die letzte Autorität darf nicht entfernbar sein“. Abgrenzen: Constraint-Katalog ist statisch |
| [agent-constitution (AgentPolis)](https://github.com/AgentPolis/agent-constitution) | Governance-Harness für Entscheidungen: strukturierte Review, **epistemische Ehrlichkeit**, nachträgliche Kalibrierung; jede Debatte ergibt eine hash-verkettete Kette `genesis → assessment → challenge → defense → verdict` | Lernen: `challenge`/`defense` als eigene Stufen — Widerspruch im Verfahren. Abgrenzen: Debatten-Harness, kein Gedächtnis/Kernel |
| [LawClaw](https://github.com/nghiahsgs/LawClaw) | Gewaltenteilung in drei Schichten: Verfassung (unveränderlich, im Prompt), Gesetze (`laws/*.md`, im Prompt), Vor-Gerichtsbarkeit (`judicial.md`, prüft LLM-Ausgabe **vor** Tool-Ausführung und blockt) | Lernen: Ausführungsschicht **außerhalb** des Prompts ist die einzige, die trägt. Abgrenzen: Prompt-Injektion bleibt Regelschwäche |
| [Dokimi Rule Ledger](https://github.com/intel/dokimi) | Pro Regel: die Wette, die Fälle (replay-fähige Incidents), das Datum der letzten Bestätigung; `repo compare --ledger` prüft die Wette **nur an diesen Fällen**; Skill-Neuheit („was wusste das Modell schon“) und Kürzung ohne Wissensverlust | Lernen: **Regel = Wette + Fälle + Datum**, nicht Prosa. Abgrenzen: genau P1/P3 als Produkt — §3 K2 |
| [Principles Disciple](https://github.com/csuzngjh/principles) | Lokale, eigentümer-gegovernte Schicht: Schmerzsignale aus Fehlern/Korrekturen, **genehmigte Prinzipien** dürfen Tool-Calls blocken (RuleHost), Ablehnung nennt das Prinzip; Prinzip wird nur aktiv, wenn es „Evidenz, Replay und Betreiber-Review“ übersteht; Verhaltens-Regressionstests | Lernen: **Ablehnungsgrund nennt die Regel** — Isaac sollte das auch tun. Abgrenzen: nächster Nachbar zu P1; keine Verfassungsebene, kein Gedächtnis |

### 2.7 Regel-Wirksamkeit und Änderungsrisiko: der Rest von P3 ist besetzt

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Lessons Outlive Their Failures](https://arxiv.org/abs/2610.32578) | Sechs-Wochen-Fallstudie: Ledger mit 118 Agentenfehlern, Fixes und Rückkehr; fünf Fehler per Counterfactual-Replay in Git-Klons mit/ohne Fix nachgespielt; Ergebnis: „lessons can outlive their failures“, Regeln brauchen ein Re-Test-Datum und Modellversion | Lernen: **Regeln mit Ablaufdatum und Modellversion** — das ist die belastbarste Idee dieser Runde. Abgrenzen: explorative Einzel-Repo-Studie, kein Werkzeug |
| [agent-risk](https://arxiv.org/abs/2610.16280) | Risiko einer Agentenänderung **vor** dem Lauf: Replay beider Regelversionen auf aufgezeichneten Eingaben bis zur **ersten Abweichung**, Einordnung in drei Fälle, Teilergebnisse bei unvollständigen Protokollen | Lernen: „bis zur ersten Abweichung“ ist der billige Vergleich. Abgrenzen: Bewertungsframework, keine Laufzeit |
| [microsoft/agent-learning](https://github.com/microsoft/agent-learning) | `audit_run` gleicht einen Policy-Update-Lauf ohne Ausführung ab: welche aufgezeichneten Ergebnisse haben die Policy geändert, und reproduzieren diese Eingaben das gespeicherte Update | Lernen: **Update-Audit ohne Ausführung** ist die richtige Prüfform. Abgrenzen: RL-Zuschnitt, nicht Regelwerk |
| [freedom-replay](https://github.com/ambradan/freedom-replay) | Audit eines vollständigen Aufrufprotokolls: Eingabe pro Entscheidungspunkt rekonstruieren, gegen mehrere Substrate trocken nachspielen, erste Ausgabe deterministisch klassifizieren, mit der eigenen Historie vergleichen; Fallstudie 103 Aufrufe/35 Tage | Lernen: Substrat-Vergleich zeigt, ob Verhalten am Modell oder am Kontext hing. Abgrenzen: Skriptsammlung, kein Produkt |
| [Replayable Financial Agents](https://arxiv.org/abs/2601.15322) | Determinismus-/Treue-Harness: Replay misst, ob Entscheidungen fest bleiben, während Pfade wechseln — und macht explizit, wann ein Datensatz zu grob für die nächste Frage ist | Lernen: **Pfadwechsel ≠ Entscheidungswechsel** sauber trennen. Abgrenzen: Finanzdomäne, Messung statt Zertifikat |

### 2.8 Erinnerung unter Widerspruch: „behalten und belegen“ ist gebaut

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [memvara](https://github.com/memvara/memvara) | Bitemporal (wann wahr / wann erfahren); Widerspruch wird **ohne Modell** über Kardinalität des Prädikats aufgelöst; `why()` liefert die zitierten Episoden und den überholten Claim; `forget()` behält Historie, `erase()` löscht mit Bericht | Lernen: **Kardinalität als Schema-Eigenschaft** macht Konflikte zu einem Lookup. Abgrenzen: eigener Memory-Stack, den Isaac nicht braucht |
| [LEDGER (Paper)](https://arxiv.org/abs/2611.20927) | LLM schlägt Fakten vor, **explizite Regeln** entscheiden: `restate` / `supersede` / `dispute` / `introduce`; ein Widerspruch aus weniger verlässlicher Quelle wird „for audit kept, never retrieved“ | Lernen: `dispute` als vierter Ausgang — Konflikt wird **aufbewahrt, aber nicht benutzt**. Abgrenzen: Memory-Layer als Forschungsprototyp |
| [temporal-graphrag-memory](https://github.com/hanaml-lab/temporal-graphrag-memory) | Order-invariantes bitemporales Abgleichen: append-only Ledger modul-getaggter Aussagen, Zeitlinie wird aus **allen** Evidenzen neu berechnet (Viterbi, O(nK)), Vertrauen pro Segment | Lernen: Reihenfolge der Evidenz darf das Ergebnis nicht ändern. Abgrenzen: Graph-RAG, kein Kernel |
| [LatticeMind](https://arxiv.org/abs/2608.08236) | Konfliktbewusster Speicher: expliziter Item-Status, billige symbolische Prüfung, LLM-Abgleich nur für ungelöste semantische Fälle; 0,97 gegen 0,61 Baseline | Lernen: **erst symbolisch, dann Modell** — Kosten und Determinismus. Abgrenzen: Multi-Agent-Zuschnitt |
| [CoMMA](https://aclanthology.org/2026.aacl-long.88.pdf) | Auflösung zur **Lesezeit**: Claim-Extraktion, Konflikt-Cluster pro (Entität, Slot), Frage-Intent entscheidet, welche Aussage gilt; der Speicher bleibt unverändert | Lernen: Frage-Absicht entscheidet über „aktuell“ vs. „historisch“. Abgrenzen: QA-Zuschnitt |
| [Mneme](https://github.com/BrettNye/Mneme) | Append-only Claim-Ledger, Überschreibung statt Löschung mit voller Lineage; jede servierte Überzeugung ist **bit-for-bit replaybar** (`exact` oder benannte Divergenz); Beta-Konfidenz mit Evidenzmenge | Lernen: „warum glaubte ich das“ ist mit Replay beantwortbar. Abgrenzen: eigener Substrat-Stack |
| [H-MEM](https://github.com/Meterless/H-MEM) | Scanner findet Kandidaten-Konflikte, Resolver entscheidet per gewichteter Heuristik oder übergibt an einen Menschen; **jede Auflösung wird auditiert** (`keep_b`, Grund, Konfidenz) | Lernen: Auflösungsentscheidung als eigenes Audit-Ereignis. Abgrenzen: Bibliothek |
| [GapTime](https://github.com/davccavalcante/gaptime) | Bitemporaler Graph, Konträr-Erkennung über Kardinalität, **13 Allen-Intervallrelationen**: ältere Tatsache wird nur über den widersprochenen Abschnitt geschlossen, Präfix/Suffix bleiben | Lernen: „nur die widersprochene Spanne schließen“ ist präziser als Überschreiben. Abgrenzen: TypeScript-Bibliothek, kein Kernel |
| [ConflictMind](https://github.com/nitin-s17/conflictmind) | Persönlicher Assistent: bei Widerspruch debattieren beide Erinnerungen (Gemini), ein Richter synthetisiert, Ergebnis wird **mit voller Debattenhistorie** zurückgeschrieben | Lernen: Debattenhistorie als Beleg. Abgrenzen: modellabhängige Auflösung — Isaac sollte deterministisch bleiben |

### 2.9 Persönliche Kernel: Isaacs Bauform existiert mehrfach

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [agentbox](https://github.com/fstubner/agentbox) | Haushalts-Assistent auf lokalem Modell: jeder sieht nur eigene Mail/Kalender/Erinnerungen; „für wen handelt der Assistent“ kommt aus der Session, **nie** aus einem Tool-Argument; Erinnerung wird vor dem Speichern vom Menschen geprüft; kein Shell | Lernen: **Identität nie als Tool-Parameter** — direkte Härtung für Isaacs Tool-Schema. Abgrenzen: Bauform = Isaacs Anspruch, nur mehrbenutzerfähig |
| [Creel](https://github.com/Creel-ai/creel) | Pro Tool ein eigener Container; Guardian: DeBERTa-Klassifikator (~10 ms), optionale LLM-Prüfung, YAML-Policy `<1 ms`, Kohärenzprüfung gegen die ursprüngliche Absicht | Lernen: Kohärenzprüfung „passt der Aufruf zur Absicht“ ist billig. Abgrenzen: Docker-Abhängigkeit widerspricht stdlib-Anspruch |
| [JARVIS-OS](https://github.com/1AngelMicka/jarvis-os) | Lokal-first: Erinnerung mit drei Datenschutzstufen, nächtliche Konsolidierung, **deterministische Meinungsänderung** (alter Fakt ersetzt, Versionen), `SKILL.md`-Import erst nach Review nutzbar, gefährliche Fähigkeiten bis zum Häkchen gesperrt, **Ordner-Fingerprint bei jeder Nutzung**, <12 Tools pro Turn semantisch gewählt | Lernen: Fingerprint pro Nutzung + Tool-Budget pro Turn. Abgrenzen: genau Isaacs Nische, bereits gebaut |
| [FRIDAY](https://github.com/LakshyaBadjatya/Friday) | Ein fail-closed Broker für jede Aktion: validieren → Reversibilität ableiten → Gate (unbekanntes Tool = verboten) → Secret-Injektion zur Laufzeit → ausführen → **ein** hash-verketteter Audit-Record | Lernen: Reversibilität **ableiten**, nicht deklarieren. Abgrenzen: keine Verfassung, kein Regel-Lernen |
| [ArgentOS Core](https://github.com/ArgentAIOS/argentos-core) | Eigenes „AI-Betriebssystem“: Alignment-Dokumente (SOUL/IDENTITY), dreistufige Intent-Policy, Heartbeat mit Verträgen/Versprechen und Bewertung, Selbstverbesserung aus Lektionen | Lernen: „Versprechen“ als prüfbares Objekt ist eine eigene Idee. Abgrenzen: Feature-Fläche ohne Evidenzmodell |
| [PersonalClaw](https://github.com/PersonalClaw/PersonalClaw) | Self-hosted Agenten-OS für eine Person: Tool-Approval-Modi, Shell-Denylist, Egress-Guard, Sicherheitslog mit **HMAC pro Eintrag** (Änderung erkannt, Löschung nicht), ehrliche Kennzeichnung der einen nicht erzwingbaren Berechtigung; fehlgeschlagene Läufe landen im Posteingang | Lernen: **nicht erzwingbare Berechtigung ehrlich benennen** — Vorbild für Isaacs `privilege.py`-Doku. Abgrenzen: UI-/Produkt-lastig |
| [octorato](https://github.com/CarlosCaPe/octorato) | Ordner aus Klartext: Regeln, Skills, Rollen; „jede Regel hängt an einer automatischen Prüfung — eine Regel ohne Prüfung zählt nicht“; Kundenordner versiegelt; pro Lauf ein Receipt | Lernen: Regel ohne Prüfung = keine Regel (harte Kopplung Regel↔Check). Abgrenzen: `~/.claude`-Ökosystem, kein Kernel |
| [Zora](https://github.com/ryaker/zora) | Lokaler Agent: `policy.toml` wird **vor jeder Aktion** geladen (nicht im Kontext, der durch Kompaktierung verloren geht), Standard „locked“, Dual-LLM-Quarantäne (CaMeL), Aktionsbudget + Irreversibilitätsbewertung | Lernen: Policy außerhalb des Kontextfensters halten. Abgrenzen: Produktvergleich im README ist Marketing |

### 2.10 Evidenz-Ebene mit Gegenprobe

| Projekt | Kernmechanismus | Was Isaac daraus lernen / wovon abgrenzen |
|---|---|---|
| [Operational Evidence Plane](https://github.com/agent-runtime-evidence/operational-evidence-plane) | Über dem gespeicherten Decision Record: OPA-Eingabekontext aus SQLite rekonstruieren, **anderes Policy-Bundle einsetzen**, OPA deterministisch neu laufen lassen, Original-vs-Counterfactual-Diff gegen Schema ausgeben; `decision_changed: false` ist ein **Ergebnis**, kein leerer Lauf | Lernen: „die Policy ist als Ursache ausgeschlossen, reproduzierbar statt argumentiert“ — die stärkste billige Beweisführung, die ich in vier Runden gesehen habe. Abgrenzen: OPA/SQLite-Stack, kein persönlicher Kernel |

**Zählung:** 2.1 = 10 · 2.2 = 10 · 2.3 = 9 · 2.4 = 10 · 2.5 = 9 · 2.6 = 6 · 2.7 = 5 · 2.8 = 9 · 2.9 = 8 · 2.10 = 1 → **77**.

---

## 3. Rangliste der Differentiator-Kandidaten

Geprüft wurden sechs Kandidaten. Zwei sind **nicht widerlegt** (K1, K6), vier sind **widerlegt**.
Keiner der beiden offenen ist ein Burggraben; beide sind Kombinationen ohne belegten Bedarf.
Reihenfolge: stärkster zuerst.

| Rang | Kandidat | Nächstes Marktprojekt | Urteil |
|---|---|---|---|
| 1 | **K1 — Die Verfassung ist die Beweisautorität** | [agent-constitution (AgentPolis)](https://github.com/AgentPolis/agent-constitution) | **dünn, nicht widerlegt** — Kombination aus Verfassung + Gedächtnis + Regel-Ledger in *einem* lokalen Kernel nicht gefunden |
| 2 | **K6 — Verfassungsänderung nur mit Gegenprobe** | [constitutional-agent-governance](https://github.com/CognitiveThoughtEngine/constitutional-agent-governance) | **dünn, nicht widerlegt** — Ratifizierung existiert, Gegenprobe existiert, zusammen nicht |
| 3 | **K2 — Regel-Lebenszyklus mit Re-Test und Ausmusterung** | [Dokimi Rule Ledger](https://github.com/intel/dokimi) | **widerlegt** — inkl. Replay-Fällen und Urteil |
| 4 | **K3 — Widerspruch behalten, Gewinner belegen** | [Mneme](https://github.com/BrettNye/Mneme) | **widerlegt** — drei Implementierungen, eine mit Replay pro Überzeugung |
| 5 | **K4 — Skill-Installation als Vertrag mit Rücknahme** | [SkillLedger](https://github.com/skillledger/skillledger) | **widerlegt** — Signatur, Fähigkeitspolicy, Laufzeit-Proxy, Widerruf |
| 6 | **K5 — Zwei Leser, ein Byte** (Besitzer-Sicht und Prüfer-Sicht aus denselben Bytes) | [halo-record](https://github.com/bkuan001/halo-record) | **widerlegt** — Report rechnet die Kette im Browser des Lesers nach |

### K1 — Die Verfassung ist die Beweisautorität (dünn, nicht widerlegt)

**Behauptung:** Die Verfassung legt nicht nur Regeln fest, sondern **welche Evidenzklasse eine
Aussage stützen darf** (beobachtet / berichtet / erschlossen / ungeprüft) — und derselbe
Datensatz beweist sowohl die Handlung als auch den Wert der Regel, die sie erlaubte.

**Nächstes Marktprojekt:** [AgentPolis/agent-constitution](https://github.com/AgentPolis/agent-constitution)
(hash-verkettete Governance-Kette `assessment → challenge → defense → verdict`, epistemische
Ehrlichkeit, nachträgliche Kalibrierung) und
[constitutional-agent-governance](https://github.com/CognitiveThoughtEngine/constitutional-agent-governance)
(sechs Gates, 12 Constraints, Trajektorien-Risiko).

**Warum die Kombination dort fehlt:** Beide regeln ein **Verfahren** (Debatte bzw. Gate-Katalog)
über eine Entscheidung. Keines von beiden misst, ob die *eigene* Regel etwas bewirkt hat, und
keines hat ein Gedächtnis, dessen Einträge die Evidenz tragen. Umgekehrt hat
[Principles Disciple](https://github.com/csuzngjh/principles) die Regel-Wirkung, aber keine
Verfassungsebene, die Evidenzklassen definiert. Die Kombination habe ich in dieser Runde nicht
gefunden.

**Warum sie trotzdem kein Burggraben ist:** Die Teile liegen in drei Systemen offen; ein fähiges
Team setzt sie in Wochen zusammen. Es gibt **keinen belegten Marktbedarf** für „Verfassung als
Beweisautorität in einem Ein-Personen-Kernel“, und `docs/ISAAC_2.0_MASTERPLAN.md` §17 Regel 3–4
verbietet die Behauptung, die daraus ein Produkt machen würde. **Negativbefund meiner Suche, kein
Beweis der Abwesenheit.**

### K6 — Verfassungsänderung nur mit Gegenprobe (dünn, nicht widerlegt)

**Behauptung:** Eine Änderung an der Verfassung ist nur zulässig, wenn eine **Gegenprobe**
(Replay oder Counterfactual) zeigt, dass sie das beobachtbare Verhalten ändert — nicht nur die
Formulierung.

**Nächstes Marktprojekt:**
[constitutional-agent-governance](https://github.com/CognitiveThoughtEngine/constitutional-agent-governance)
(Ratifizierung mit Gewaltentrennung, Autoritätsstufen, Schutz der letzten Autorität) und
[Gamferno/agent-constitution](https://github.com/Gamferno/agent-constitution) (sechs
Qualitäts-Gates vor dem Änderungs-PR). Dazu die Gegenprobe-Seite:
[Operational Evidence Plane](https://github.com/agent-runtime-evidence/operational-evidence-plane)
(Policy-Bundle austauschen, OPA neu laufen lassen, Diff ausgeben) und
[agent-risk](https://arxiv.org/abs/2610.16280) (Replay bis zur ersten Abweichung).

**Warum die Kombination dort fehlt:** Die Verfassungssysteme ratifizieren über **Autorität und
Form** (wer darf, wie viele Gates), nicht über **Verhalten** (ändert die Änderung einen Lauf?).
Die Evidenzsysteme erzeugen die Gegenprobe, haben aber keine Verfassung, die sie erzwingt.
Beides zusammen — „Änderung ohne Gegenprobe wird nicht ratifiziert“ — habe ich nicht gefunden.

**Warum sie kein Burggraben ist:** Der Nutzen ist klein (eine Zeremonie mehr), der Aufwand
erheblich (Replay für Verfassungsänderungen), und der Effekt ist nicht sichtbar nach außen.
Isaac sollte das **nicht** als Einzigartigkeit verkaufen.

### K2 — Regel-Lebenszyklus mit Re-Test und Ausmusterung (**widerlegt**)

**Behauptung:** Eine Regel trägt ein Ablaufdatum; ein Replay entscheidet, ob der Fehler, gegen
den sie geschrieben wurde, noch auftritt; wenn nicht, wird sie mit Beleg ausgemustert.

**Nächstes Marktprojekt:** [Dokimi](https://github.com/intel/dokimi) führt genau dieses Ledger:
„one row per rule with that bet written down, the cases that stand for the failures the rule was
written to prevent, and the date a person last confirmed it still earns its place“;
`repo compare --ledger` prüft die Wette an diesen Fällen und gibt ein Urteil. Dazu
[arXiv 2610.32578](https://arxiv.org/abs/2610.32578): 118-Fehler-Ledger, fünf Replays,
„lessons can outlive their failures“, Empfehlung Re-Test-Datum + Modellversion. Und
[Principles Disciple](https://github.com/csuzngjh/principles): Prinzip wird nur aktiv, wenn es
„Evidenz, Replay und Betreiber-Review“ übersteht, mit Verhaltens-Regressionstests.

**Urteil: widerlegt.** Das ist P1 + P3 in einem Werkzeug, von Intel, mit Urteil pro Regel. Isaac
kann es nachbauen; er kann es nicht als neu behaupten.

### K3 — Widerspruch behalten, Gewinner belegen (**widerlegt**)

**Behauptung:** Zwei widersprüchliche Erinnerungen bleiben beide erhalten; es wird festgehalten,
welche gilt, warum, und mit welchem Beleg — nachrechenbar.

**Nächstes Marktprojekt:** [Mneme](https://github.com/BrettNye/Mneme) (append-only Claim-Ledger,
Überschreibung mit Lineage, jede servierte Überzeugung bit-for-bit replaybar) und
[memvara](https://github.com/memvara/memvara) (bitemporal, deterministische Auflösung über
Kardinalität, `why()` mit Quelle und überholtem Claim). Dazu
[LEDGER](https://arxiv.org/abs/2611.20927) mit dem Ausgang `dispute`: „kept for audit, never
retrieved“.

**Urteil: widerlegt.** Sogar der Sonderfall „behalten, aber nicht benutzen“ ist publiziert.

### K4 — Skill-Installation als Vertrag mit Rücknahme (**widerlegt**)

**Behauptung:** Installation beweist, welche Fähigkeiten der Skill erreicht; Deinstallation
beweist, was er verändert hat; der Besitzer kann beides prüfen.

**Nächstes Marktprojekt:** [SkillLedger](https://github.com/skillledger/skillledger) (SLSA L3,
Sigstore, Tessera-Log, OPA-Fähigkeitspolicy, Laufzeit-Proxy), [skilly](https://github.com/scalefocus/skilly)
(zweistufige Prüfung, unveränderlicher Ref, Drift-Nachprüfung) und
[skilltrust](https://github.com/random1st/skilltrust) (Notarisierung, Widerruf, Wiederherstellen
veränderter Bytes).

**Urteil: widerlegt.** Der Vertrag existiert; nur die Ruecknahme-*Evidenz* (was hat der Skill im
Gedächtnis geändert) ist nirgends explizit — das ist zu dünn für einen Kandidaten und wird hier
nicht als Rang geführt.

### K5 — Zwei Leser, ein Byte (**widerlegt**)

**Behauptung:** Aus denselben Bytes entstehen zwei Ansichten: eine in Klartext für den Besitzer,
eine prüfbare für einen Prüfer — und beide sind nachrechenbar.

**Nächstes Marktprojekt:** [halo-record](https://github.com/bkuan001/halo-record): der
HTML-Report „re-computes the hash chain in the reader's browser and renders what it displays
from the records it verified“; `LIMITS.md` benennt gleichzeitig, was die Kette **nicht** beweist.

**Urteil: widerlegt.** Genau diese Doppelansicht ist gebaut — inklusive ehrlicher Grenzen.

### Was die Rangliste insgesamt sagt

1. **Kein Kandidat trägt als Einzigartigkeit.** Zwei sind offen, aber dünn; vier sind widerlegt.
2. **Die stärkste Idee dieser Runde ist keine von Isaac:** „Ablehnung ist Evidenz“ (CAGE),
   „Lücke als Ereignis“ (gate-oc-audit), „Regel ohne Prüfung zählt nicht“ (octorato),
   „nicht erzwingbare Berechtigung ehrlich benennen“ (PersonalClaw). Vier billige
   Korrektheitsgewinne, alle Kategorie C — kein Grund, die Mission neu zu erfinden.
3. **Die Mission bleibt beantwortet:** 308 Einträge, keine Funktion, die es „so nicht gibt“.
   Die letzte belastbare Aussage bleibt die aus Runde 3 §3: Isaac bescheinigt auf dem Rechner
   des Besitzers, welche seiner Regeln und Erinnerungen etwas bewirkt haben — ein Ort, kein
   Burggraben.

---

## 4. Duplikate und Namenskollisionen

| Eintrag | Status |
|---|---|
| [traceforge](https://github.com/ElijahUmana/traceforge) | **ausgeschlossen** — steht bereits in Runde 1 (§3.2). Nur deshalb nicht in der Zählung. |
| [agenttrace (yfwmaniish)](https://github.com/yfwmaniish/agenttrace) | **Namenskollision** mit Runde 1 „[AgentTrace (RLRA)]" und Runde 3 „[AgentTrace (AjayMaan13)]". Drei verschiedene Projekte, ein Name — bei Zitaten immer mit Autor nennen. |
| [AgentLedger (substrateagnostic)](https://github.com/substrateagnostic/agentledger) und [AgentLedger (cluthrv)](https://github.com/cluthrv/agentledger) | **Namenskollision innerhalb dieser Runde** — beide gezählt, weil Mechanik und Reifegrad abweichen (Ed25519/RFC 8785 vs. Merkle-Sealing). |
| [Signet (therandomsecurityguy)](https://github.com/therandomsecurityguy/signet) und [Signet (Prismer-AI)](https://github.com/Prismer-AI/signet) | **Namenskollision innerhalb dieser Runde** — Registry vs. Receipt-Proxy. |
| [agent-constitution (Gamferno)](https://github.com/Gamferno/agent-constitution) und [agent-constitution (AgentPolis)](https://github.com/AgentPolis/agent-constitution) | **Namenskollision innerhalb dieser Runde** — PR-Selbständerung vs. Debatten-Governance. |
| [Decision Trace (logicoflife)](https://github.com/logicoflife/decision-trace) | **Kollision mit Isaacs eigenem Modul** `decision_trace.py` — nicht dasselbe Ding. Bei Verweisen immer „Decision Trace (logicoflife)" schreiben. |
| PoE, NovaFabric, AgentReplay, CertPro, Reconciler, RuleReceipt, Tracekit, AgentLens, PCM, Delivered-Not-Used | Runde 1–3 — hier nur als Vergleich genannt (K2, K3, K5), **nicht** gezählt. |

---

## 5. Verifikation dieser Runde

**Gezählt:** 77 Zeilen in §2 (10 + 10 + 9 + 10 + 9 + 6 + 5 + 9 + 8 + 1).
Jede Zeile hat genau eine Projekt-URL.

**URLs geprüft:** alle 77 am 2026-12-02 per HTTP-Abruf getestet — **77 × HTTP 200**, keine 404,
keine Weiterleitung auf eine andere Seite. Die 19 Papers/Docs sind zusätzlich inhaltlich gelesen
(Abstract bzw. Dokumenttext), nicht nur der Statuscode.

**Negativliste geprüft:** Namen und URLs der drei Vorrunden extrahiert (230 Namen, 246 URLs) und
per Schnittmenge verglichen. Ergebnis: **keine** gemeinsame URL; eine Namenswiederholung
(`traceforge`), die ausgeschlossen wurde. Alle anderen Gleichklänge sind in §4 als
Namenskollision markiert, nicht als Dublette gezählt.

**Nicht geprüft:** Laufzeitverhalten der Projekte (nur README, Doku, Abstract und bei vier
Projekten `LIMITS.md`/Spez-Auszüge gelesen); Sternzahlen und Aktivität; Lizenzen (nur wo ein
Vorschlag davon abhing: Dokimi, Mneme, AgentLedger, LEO/AGB nicht geprüft); ob die Papiere
Code veröffentlicht haben.

**Nicht geändert:** kein Code, keine Runtime, keine Verfassung. Kein Eingriff in
`decision_trace.py` oder `audit.py` (P2 bleibt offen).

---

## 6. Offene Entscheidung (unverändert)

Diese Runde hat **keine neue Freigabe** erzeugt und **keine** erteilt. Offen bleibt allein:

**Wird P2 (`decision_trace.py` + `audit.py`: Warrant-Feld, Hash-Kette, `verify_chain()`)
gebaut — als Korrektheits- und Audit-Gewinn, ohne Neuheitsanspruch?**

Aus dieser Runde kommen dafür drei kleine, belegte Ergänzungen, falls P2 freigegeben wird — ohne
die Zusage zu ändern:

1. **Ablehnung protokollieren** (CAGE, Agent Passport System): ein verweigerter Aufruf ist ein
   Datensatz mit Grund, kein Loch im Trail.
2. **Lücke als Ereignis** (gate-oc-audit): „Prüfung nicht möglich“ als eigener Eintrag.
3. **Kanonisierung vor dem Hashen** (AgentLedger/RFC 8785): sonst ist der Beweis nicht
   reproduzierbar.

Wenn P2 nicht freigegeben wird, ist der Research-Teil dieser Mission mit Runde 4 abgeschlossen:
308 Einträge, drei Runden, eine Antwort. Eine Runde 5 mit derselben Frage würde nur wiederholen,
was Runde 3 und 4 belegt haben.

