# Isaac — Tiefenanalyse Runde 3 (2026-12-01)

**Auftrag:** ≥50 Projekte, die in Runde 1 (83) und Runde 2 (95) **nicht** vorkamen,
gegen die **verbliebene Positionierungs-These** prüfen:

> „Hash-Kette über die *eigene* Aufzeichnung + Replay-Zertifikat: eine Bescheinigung,
> dass eine Wiederausführung den aufgezeichneten Lauf tatsächlich reproduziert hat."

**Status:** Research-Artefakt. **Keine** Runtime-, Verfassungs- oder Code-Änderung.
Nichts committet, nichts gepusht, nichts deployed.

**Vorrunden:** [`Runde 1`](deep-analysis-2026-11-30.md) · [`Runde 2`](deep-analysis-2026-11-30-round2.md)

---

## 0. Suchfelder dieser Runde

Die Frage ist eng, deshalb sind die Suchfelder es auch. Gesucht wurde nicht mehr nach
„irgendwas mit Agenten", sondern nach Systemen, die **eine Ausführung bescheinigen**
(und nicht nur beobachten):

| Feld | Warum | Ergebnis |
|------|-------|----------|
| Deterministisches Record/Replay (OS-Ebene) | Gibt es dort ein Zertifikat oder nur ein Werkzeug? | 7 Systeme — **kein Zertifikat**, nur Reproduktion |
| Agent-Observability mit Replay | Wer spielt Läufe ab und behauptet „exakt"? | 8 Produkte/Systeme — **NovaFabric schließt die Lücke** |
| Supply-Chain-Attestation | Das reifste „Zertifikat"-Vokabular | 8 Standards/Tools — **bescheinigen Builds, nicht Läufe** |
| Reproduzierbarkeit in der Wissenschaft | Dort heißt das Ding wirklich „Zertifikat" | 6 Projekte — **CertPro/Reconciler = Namensvettern** |
| Proofs (PCC, zk, TEE) | Kann ein Beweis einen Lauf bescheinigen? | 8 Arbeiten — **PoE formalisiert genau die These** |
| Attribution/Ablation | Beliebiger Baustein „hat X etwas bewirkt?" | 10 Arbeiten — Feld dicht |

**Wichtig:** Diese Runde sollte die These *stützen*. Sie hat sie **beendet**. Der Grund
steht in §1 und ist nicht wegzudiskutieren.

---

## 1. Befund vorab: die letzte These ist gefallen

Die verbliebene Positionierung war bewusst schmal gewählt, weil Runde 2 alle Einzelbausteine
(U1–U4) als Prior Art entlarvt hatte. Sie lautete: *die Bausteine mögen bekannt sein, aber
niemand kombiniert eine Hash-Kette über die eigene Aufzeichnung mit einem Zertifikat, das die
Replay-Treue bescheinigt.* **Drei Funde widerlegen genau diese Kombination:**

### 1.1 [Proof of Execution (PoE)](https://arxiv.org/html/2607.05397) — die These als Paper

Eine Ausführung ist dort ein Tripel `x = (C, T, R)`: Vertrag `C`, versiegelter kausaler
Event-Stream `T` (ECES, append-only, kryptografisch versiegelt, `prev_event_hash` pro Event)
und **Replay-Kontext `R`** (Planner-Version, Modell-/Persona-Hash, Policy-Snapshot-Hash,
Memory-Snapshot-Hash, Tool-Schemas, Seeds, aufgefangene externe Eingaben pro Event).
Invariante `I4` verlangt genau die Kette (`e_i.prev_event_hash = H(e_{i-1})` plus Signatur),
Garantie `G5` ist **Replayability** („replay under (C,T,R) … yields the same terminal result
and persistent state delta"), und das Artefakt heißt **Execution Attestation Certificate**
(EAC), ausgestellt **nur wenn** `PoE = 1`, kein Invariant verletzt ist und der Replay erfolgreich
war. Dazu ein TypeScript-Prototyp mit Messungen (≈2,7 ms, 4,4 % Overhead, 8-Events-Trace ≈1,1 KB).

Das ist die These. Nicht „ähnlich", nicht „inspiriert" — dieselbe Aussage in formaler Form,
mit Beweis, Prototyp und Angriffs-Tests, publiziert am 2026-07.

### 1.2 [NovaFabric](https://arxiv.org/html/2609.12582) — die These als System

Ein Agentenlauf wird in eine portable **Run Capsule** über ein 15-Entitäten-Schema geschrieben
(`trace.jsonl`, `model-calls.jsonl`, `tool-calls.jsonl`, `env.lock`, `replay.yaml`, …), versiegelt
durch **DSSE-Signatur über die ganze Session + RFC-3161-Zeitstempel + append-only Merkle-Log**,
dazu eine Redaction-Attestation. Danach **vier Replay-Modi** und ein offline prüfbares
**Evidence Bundle** (drei in-toto-Statements in DSSE-Hüllen). Gemessene Eigenschaften:
100 % Model- und MCP-Tool-Call-Erfassung, Tamper-Erkennung 3/3 Mutationsklassen, Replay ohne
einen einzigen Live-Modellaufruf.

Auch hier: die These, aber als lauffähiges System mit Evaluationszahlen.

### 1.3 [AgentReplay](https://github.com/gadda00/agentreplay) — die These als OSS-Paket

MIT-Lizenz, PyPI, „Bit-exact replay of agent runs with zero model calls — record once, replay
forever, mutate freely". Der README nennt die Konkurrenz namentlich (LangSmith, Langfuse,
AgentOps, Laminar) und begründet die Lücke damit, dass deren „time travel" Checkpoint-Restart
ist und der Modellaufruf nicht gepinnt wird — also exakt die Argumentation, die in Runde 2 für
Isaac aufgeschrieben wurde.

### 1.4 Was das für die These bedeutet

**Sie ist als Fähigkeit nicht mehr behauptbar.** Wer „Hash-Kette + Replay-Zertifikat" als
Alleinstellungsmerkmal schreibt, schreibt gegen ein Paper mit Beweis, ein System mit Messungen
und ein OSS-Paket an. Der einzige Unterschied, der bleibt, ist **nicht** die Fähigkeit:

- PoE ist Infrastructure-first (Gateway/Effector/Recorder, Vertrag als Autorität, TypeScript,
  Single-Node-Prototyp, Cloud-Zuschnitt).
- NovaFabric ist Beweis-Substrat für fremde Agenten (Kapsel um einen Lauf herum), nicht ein
  Kernel, der seine eigenen Entscheidungen bescheinigt.
- AgentReplay bescheinigt *Reproduktion*, nicht *Zulässigkeit* und nicht *Wirkung*.

Das ist eine Architektur- und Zweckentscheidung, kein Burggraben. §3 sagt, was daraus folgt.

---

## 2. Projekt-Inventar — 53 neue Einträge

53 paarweise verschiedene Einträge, geprüft gegen die 83 Runde-1- und 95 Runde-2-Namen.
**Kein Eintrag wiederholt eine Vorrunde**; die eine Namenskollision ist in der Zeile markiert.
Urteil: **These-Killer** = widerlegt die Positionierungs-These · **Baustein** = liefert ein
Teil, das Isaac noch nicht hat · **Muster** = Idee, kein Import · **nichts neu** = Isaac-Prinzip
schon gedeckt · **Randnotiz** = nur als Vergleichswert relevant.

### 2.1 Deterministisches Record/Replay auf OS-Ebene

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [rr](https://rr-project.org/) | Zeichnet eine Prozessgruppe auf (Syscall-Ergebnisse, Signale, nichtdeterministische CPU-Effekte), spielt dieselbe Ausführung deterministisch ab, mit Reverse-Execution unter GDB; durable, portable Traces | **Baustein** — der Maßstab für „deterministisch", den Isaac nie erreicht (kein LLM-Call ist pinningsfähig) |
| [Hermit](https://github.com/facebookexperimental/hermit) | Deterministische Ausführungsumgebung (ptrace/Reverie): kontrolliert Scheduling, Zeit, Zufall, CPUID; `record`/`replay` sind **experimentell**, `run --verify` prüft nur Output/Status/Logs und ist laut README **„not strict determinism"** | **These-Killer (Nuance)** — selbst hier kein Treue-Zertifikat, nur ein Diagnosewerkzeug |
| [Reverie](https://github.com/facebookexperimental/reverie) | ptrace-Backend, auf dem Hermit aufsetzt; Syscall-Interception/Emulation für deterministische Sandboxes | **Baustein** (Infrastruktur) |
| [Undo Engine / LiveRecorder](https://docs.undo.io/TechnicalDetails.html) | Zeichnet **nur die nichtdeterministischen Operationen** auf (JIT-Binary-Translation) plus Copy-on-Write-Snapshots; Replay synthetisiert die Nichtdeterminismen aus dem Event-Log | **Muster** — „nur Nichtdeterminismus aufzeichnen" ist die richtige Sparsamkeitsregel für Isaacs Trace |
| [GPUReplay](https://dl.acm.org/doi/10.1145/3724381) | Record/Replay für GPU-Workloads; validiert, dass Replays korrekt sind, und verhindert damit eine Klasse von CVEs im Deployment | **Randnotiz** — gleiche Idee, andere Ebene |
| [rdb (Replay Debugging)](https://iacoma.cs.uiuc.edu/iacoma-papers/isca14_1.pdf) | Erste Scheme, die **exaktes** Replay trotz Debug-Eingriffen garantiert (instrumentierter Code erzeugt identisches Binary) | **Muster** — „exakt" braucht eine definierte Grenze, nicht eine Behauptung |
| [Deterministic Record-and-Replay (CACM)](https://cacm.acm.org/practice/deterministic-record-and-replay) | Übersicht: RR, Execution-Integrity-Ansätze, GPUReplay; unterscheidet **voll-deterministisch** von „mostly deterministic" | **Muster** — das Vokabular für ehrliche Replay-Claims |

### 2.2 Agent-Observability und Replay von Agentenläufen

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [NovaFabric](https://arxiv.org/html/2609.12582) | Run Capsule (15 Entitäten), DSSE-Seal + RFC 3161 + Merkle-Log + Redaction-Attestation, 4 Replay-Modi, offline prüfbares Evidence Bundle | **These-Killer** (siehe §1.2) |
| [AgentReplay](https://github.com/gadda00/agentreplay) | Record/Replay-Layer zwischen Agent und Modell/Tools/Netz/Uhr; bit-exakte Wiedergabe ohne Modellaufruf, Mutationen erlaubt; MIT | **These-Killer** (siehe §1.3) |
| [AgentOps](https://www.agentops.ai/) | MIT-lizenzierte Agenten-Observability; Sessions/Agents/Workflows/Operations als Span-Hierarchie, „Time Travel Debugging — rewind and replay agent runs" | **nichts neu** — Replay ist hier Feature, nicht Beweis |
| [Laminar](https://laminar.sh/docs/tracing/introduction) | Beim Rerun ab Schritt werden frühere LLM-Calls **gemockt** (Originalantworten), externer Zustand (Browser-DOM, Sandbox, History) wiederhergestellt; versioniert Agent anhand Prompt/Tools | **Muster** — Mock-Replay ist die billige Variante, die Isaac leisten könnte |
| [Microsoft Foundry Trace Replay](https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/trace-agent-replay) | Rein **lesende** Inspektion von Conversation-Traces (User-/Trajectory-View) mit Playback-Steuerung; kein Re-Execution | **Randnotiz** — „Replay" heißt in der halben Branche nur „angucken" |
| [AgentTrace (AjayMaan13)](https://github.com/AjayMaan13/AgentTrace) | Forkt einen Lauf an einem Schritt, fährt Kontroll- und Treatment-Arm N-mal, vergleicht Erfolgsraten mit Fisher-Exact-p | **Muster (Namenskollision)** — nicht identisch mit Runde 1 „AgentTrace (RLRA)", aber gleicher Name: bei Zitaten verwechselbar |
| [AgentSight](https://eunomia.dev/agentsight) | eBPF am Prozessrand, framework-agnostisch (Linux-gebunden); `record`-Sessions landen in SQLite, `agentsight vis` erzeugt animiertes Replay (GIF/HTML/MP4) eines Repo-Laufs | **Baustein** — Kernel-seitige Erfassung ist die einzige Variante, die ein Agent nicht selbst fälschen kann |
| [Braintrust](https://www.braintrust.dev/) | Eval-zentrierte Produktions-Observability; Traces werden zu Datasets, Replay als Debug-Session | **nichts neu** |
| [LangSmith](https://www.langchain.com/langsmith) | Trace-Speicher + Playground-Rerun; „time travel" ist Checkpoint-Restart (kritisiert von AgentReplay) | **nichts neu** |
| [W&B Weave](https://www.cognee.ai/ai-observability-tools) | Tracing/Evaluation im W&B-Ökosystem, instrumentierte Ops inkl. Retrieval — **nur über einen Vergleichsartikel belegt**, keine Primärquelle gelesen | **nichts neu** |
| [Datadog Agent Observability](https://www.cognee.ai/ai-observability-tools) | AI-Traces an APM/Infra-Monitoring angeschlossen, manuelle Spans für Memory-Operationen — **nur über Vergleichsartikel belegt** | **nichts neu** |
| [Playwright Trace Viewer](https://playwright.dev/docs/trace-viewer) | Zeichnet pro Aktion Before/Action/After-**DOM-Snapshots** in `trace.zip`, öffnet sie offline | **Muster** — „Snapshot vor/nach jeder Wirkung" ist die stärkste billige Beweisform |

### 2.3 Supply-Chain-Attestation (das reifste Zertifikat-Vokabular)

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [in-toto Attestation Framework](https://github.com/in-toto/attestation) | Statement = Subject (Name+Digest) + Predicate (typisiertes JSON); beliebige Aussagen über Herstellung prüfbar machen | **Baustein** — das Schema, in das ein Isaacs Replay-Zertifikat passen würde |
| [SLSA](https://slsa.dev/blog/2023/05/in-toto-and-slsa) | Level-Modell für Build-Integrität, nutzt in-toto-Provenance als Predicate | **nichts neu** — bescheinigt Build, nicht Lauf |
| [Sigstore cosign](https://docs.sigstore.dev/cosign/verifying/attestation) | `cosign attest` signiert in-toto-Attestations per **DSSE**, `verify-attestation` prüft sie | **Baustein** — DSSE ist der Standard-Umschlag |
| [slsa-verifier](https://github.com/slsa-framework/slsa-verifier) | Prüft Provenance gegen Builder-Identität und Quell-URI; verifiziert die Rekor-Log-Position mit | **Muster** — Verifikation als eigener Befehl, nicht als Behauptung |
| [Tekton Chains](https://tekton.dev/docs/chains/slsa-provenance) | Beobachtet abgeschlossene TaskRuns/PipelineRuns, snapshottet, formatiert SLSA-Provenance, signiert, lädt hoch | **Muster** — „nach Abschluss automatisch besiegeln" ist die richtige Platzierung |
| [GitHub Artifact Attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations) | Signierte Claims über Build-Herkunft, SLSA v1 Build L2 out of the box | **nichts neu** |
| [actions/attest](https://github.com/actions/attest) | Erzeugt Attestations (Provenance/SBOM/Custom) mit kurzlebigem Sigstore-Zertifikat | **Baustein** (Custom-Predicate-Pfad) |
| [Kettle](https://arxiv.org/html/2605.08363v1) | Build in einem TEE; Provenance-Digest wird in das attestation report-data geschrieben, Vertrauensanker ist der Hardware-Hersteller; „Verifikation wird eine Prüfung der Evidenz statt einer Wiederausführung" | **Baustein** — die stärkste denkbare Form: Beweis statt Replay |
| [Lila](https://arxiv.org/html/2601.20662v1) | Nix-`post-build-hook` erzeugt signierte Attestation aus Derivation-Hash + Output-Hashes, reicht sie an einen Aggregator; dezentrale Reproduzierbarkeitsmessung | **Muster** — Attestation pro Build, aggregiert statt zentral |
| [Attestable Build Chain](https://lab.iisec.ac.jp/~suzaki_lab/PDF/DSN-HAP26_muto.pdf) | Linux-IMA misst Dateizugriffe/ausgeführte Binaries in vTPM-PCRs, verkettet und signiert; „Build Chain Report" erlaubt Prüfung **ohne Re-Execution** | **Muster** — gemessene Kette schlägt behauptete Kette |

### 2.4 „Zertifikat" in der Reproduzierbarkeits-Forschung

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [CertPro](https://apps.allenimmunology.org/user-documentation/certpro/understand-certificates-of-reproducibility) | Erzeugt ein **„Certificate of Reproducibility"**: reproduzierbarer Trace aus Daten, Methoden, Tools, Umgebung, in einem Raum, in dem Schritte erneut laufen | **These-Killer (Namensvetter)** — das Wort „Replay-Zertifikat" ist in der Wissenschaft vergeben |
| [Reconciler](https://arxiv.org/html/2005.12660v1) | Zwei VMs bauen unabhängig, eine dritte **zertifiziert** Reproduzierbarkeit genau dann, wenn die PDFs bit-identisch sind | **These-Killer (Mechanik)** — Zertifikat = Vergleich zweier Läufe, nicht Selbstauskunft |
| [Workflow Run RO-Crate (WRROC)](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0309210) | Profile für prospektive/retrospektive Provenienz eines Workflow-Laufs, sprachunabhängig, mit Re-Execution-Unterstützung (`runcrate --run`) | **Baustein** — maschinenlesbare Lauf-Beschreibung |
| [ReproZip](https://fchirigati.com/files/papers/chirigati-tapp2013.pdf) | Verfolgt Syscalls eines Experiments und packt Binaries, Daten, Dependencies in ein selbsttragendes Paket | **Muster** — Capture statt Deklaration |
| [NixOS Reproducible Builds](https://reproducible.nixos.org/) | Bit-identische Ergebnisse aus gleicher Quelle auf unabhängiger Infrastruktur als Vertrauensmaß | **nichts neu** |
| [Guix (reproduzierbare Forschung)](https://hpc.guix.info/blog/2023/06/a-guide-to-reproducible-research-papers/) | `guix describe -f channels` pinnt die Umgebung, `guix shell -C` reproduziert sie | **Muster** — Umgebungs-Pinning ist die Voraussetzung, die Isaac nicht hat |

### 2.5 Proofs: PCC, zk, TEE

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Proof of Execution (PoE)](https://arxiv.org/html/2607.05397) | `(C,T,R)`, 5 Invarianten, 5 Garantien, EAC nur bei `PoE=1` und erfolgreichem Replay; Prototyp mit Overhead-Messung | **These-Killer** (siehe §1.1) |
| [PCM (Proof-Carrying Messages)](https://arxiv.org/html/2610.39109) | Agenten-Tool-Calls laufen über einen **attesting signer** (Schlüssel + Policy + append-only Merkle-Log, vom Agenten nicht schreibbar); Nachrichten tragen Log-Records mit RFC-9162-Inclusion-Proofs; dreiwertiges Urteil `accept` / `accept-unproven` / `reject`, plus Liste übersprungener Checks | **These-Killer (Teil)** — dreiwertige Warrant-Klasse *und* „unproven" als eigener Ausgang, publiziert |
| [zkAgent](https://eprint.iacr.org/2026/199) | SNARK für die **komplette** Agenten-Pipeline (Embedding→Transformer→Decoding), Tool-Observations via zkTLS gebunden, ein Beweis pro Transkript | **Baustein** — die theoretisch stärkste Form, praktisch auf GPT-2-Klasse begrenzt |
| [VET Your Agent](https://arxiv.org/html/2512.15892) | Host-unabhängige Verifikation von Agentenläufen: notarisierte TLS-Transkripte („Web Proofs") für API-Komponenten, TEE-Proxies als Alternative; ZKML nur für kleine Modelle | **Muster** — ehrliche Kosten/Nutzen-Aufteilung der Beweisarten |
| [zkARc](https://arxiv.org/html/2611.10031v1) | Jede Stufe eines Automated-Reasoning-Checks (Policy→Formalisierung→Solver) einzeln per zk-Beweis; Receipt bindet die Berechnungen an die konkrete Aktion | **Baustein** — „Receipt pro Stufe" statt einem Gesamtbeweis |
| [Proof-Carrying Code (Necula)](https://dl.acm.org/doi/10.1145/263699.263712) | Codebringer liefert Sicherheitsbeweis mit; Empfänger prüft billig, ohne Krypto und ohne externe Autorität | **Muster** — die Urform: Prüfer prüft, Produzent beweist |
| [Attestation Mechanisms for TEEs](https://link.springer.com/chapter/10.1007/978-3-031-16092-9_7) | Systematik lokaler/remote Attestation: Claims, Messungen, Verifier-Rollen | **Muster** (Vokabular) |
| [ZKP-based verifiable ML (Survey)](https://link.springer.com/article/10.1007/s10462-026-11557-y) | Verifiable Inference als definierte Eigenschaft: Ergebnis stammt wirklich aus Modell+Input+Verfahren | **Muster** — genau die Definition, die Isaacs Replay-Zertifikat bräuchte |

### 2.6 Attribution und Ablation („hat X etwas bewirkt?")

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Delivered, Not Used](https://arxiv.org/html/2611.01718v1) | Bewertet Agenten-**Memory am Verwendungspunkt**: pro Eintrag `acted on` / `selected` / nicht benutzt, Neuheit `novel`/`confirming`/`redundant`, und `uncontradicted`, wenn keine der beiden Aussagen belegt ist | **These-Killer (Rest)** — das ist Isaacs P1/P3-Gedanke (Wirkung eigener Erinnerung) als publiziertes Eval, inkl. „unbestimmt"-Klasse |
| [TRAK](https://proceedings.mlr.press/v202/park23c.html) | Datenattribution mit random-projiziertem After-Kernel; wenige trainierte Modelle statt tausender | **Muster** — Skalierungsantwort auf Datamodels |
| [Datamodels](https://proceedings.mlr.press/v202/park23c/park23c.pdf) | Fit eines linearen Prädiktors über zufällige Trainingssubsets → counterfactual „was wäre ohne dieses Beispiel" | **Muster** — die konzeptionelle Referenz für Counterfactual-Attribution |
| [TracIn](https://arxiv.org/abs/2002.08484) | Summe der Gradienten-Dotprodukte entlang des Trainingspfads als Einfluss eines Beispiels | **Muster** — „Einfluss = kumulierte Wirkung", billig zu erklären, teuer zu messen |
| [Influence Functions (Koh & Liang)](https://arxiv.org/html/2501.18887v2) | Hessian-basierte Störungsrechnung; Einordnung in eine Landschaft aus Feature-/Daten-/Komponenten-Attribution | **Muster** (Taxonomie) |
| [A Snapshot of Influence](https://proceedings.neurips.cc/paper_files/paper/2025/file/377d0752059d3d4686aa021b664a25dd-Paper-Conference.pdf) | Adaptiert TracIn auf **Online-RL** (PPO-Rollouts): Attribution pro Aktion *und* pro Return | **Muster** — nächster Verwandter zu „welche Erinnerung hat diese Entscheidung verursacht" |
| [Trajectory-Informed Memory Generation](https://arxiv.org/html/2603.10600v1) | Analysiert Läufe in clean/inefficient successes und recovery sequences; „Decision Attribution Analyzer" für alle Ausgänge, nicht nur Fehler | **Muster** — Attribution als Speisekarte für neue Memory-Einträge |
| [Intriguing Properties of Data Attribution](https://proceedings.iclr.cc/paper_files/paper/2024/file/50be7e77b9c883144940be925b608acc-Paper-Conference.pdf) | Vergleicht TracInCP/GAS/TRAK systematisch und zeigt Grenzen der Verfahren | **Muster** — warum Attribution selten belastbar ist |
| [In-Context Probing for Data Attribution](https://aclanthology.org/2025.findings-naacl.286.pdf) | Misst Beitrag eines Beispiels über die Likelihood-Verschiebung im Kontext (ICP-Score) statt über Gradienten | **Muster** — für LLMs oft praktikabler als Influence Functions |
| [DDA (Fitting Error TDA)](https://aclanthology.org/2024.emnlp-main.782.pdf) | Debias/Denoise-verfeinerte Influence Functions für LLM-Trainingsdaten; AUC 93,49 %, schlägt TracIn/TRAK/BM25/CEA | **Muster** — „einfache Attribution reicht nicht" ist belegt |

---

## 3. Was von der These übrig bleibt (ohne Schönreden)

| Behauptung | Status nach Runde 3 |
|---|---|
| „Hash-Kette über eigene Aufzeichnung" | **Weg.** Runde 2 belegte es, PoE formalisiert es (I4), NovaFabric baut es (Merkle-Log). |
| „Replay-Zertifikat" | **Weg.** PoE: EAC bei `PoE=1` + Replay; NovaFabric: Evidence Bundle; CertPro/Reconciler: der Begriff existiert in der Wissenschaft. |
| „Kombination beider" | **Weg.** Genau diese Kombination ist PoEs Beitrag (§1.1) und NovaFabrics Beitrag (§1.2). |
| „dreiwertiger Warrant (inkl. unbestimmt)" | **Weg.** RuleReceipt `can't tell` (R2), AgentLens `method` (R2), PCM `accept-unproven` (R3), Delivered-Not-Used `uncontradicted` (R3). |
| „Wirkung eigener Regeln messen" | **Weg.** claude-md-doctor / RuleReceipt / policyprop / ACE (R2). |
| „Wirkung eigener Erinnerung messen" | **Weg.** Delivered, Not Used (R3). |
| „lokal, single-owner, stdlib-only, ohne Cloud/TEE/Gateway" | **Übrig — aber kein Merkmal, sondern eine Deployment-Eigenschaft.** Kein Projekt der drei Runden macht das; gleichzeitig ist „wir sind lokal" kein Funktions-Alleinstellungsmerkmal, sondern eine Datenschutz-Aussage. |
| „Zertifikat über die *eigene Person* statt über einen Vertrag" | **Dünn.** Der Gegenstand ist anders (Memory/Skills/Persona statt Contract), die Mechanik nicht — und NovaFabric kapselt ebenfalls Persona-/Memory-Hashes im Replay-Kontext. |
| „Verfassung, die sich selbst prüft" | **Offen, aber ungetestet.** Kein gefundenes Projekt verbindet Constitution-Gates mit Replay-Evidenz; das ist jedoch eine *Kombination von Zwecken* ohne belegten Marktbedarf — und `docs/ISAAC_2.0_MASTERPLAN.md` §17 Regel 3–4 verbietet genau die Behauptung, die dafür nötig wäre. |

**Summe der drei Runden: 231 Einträge (83 + 95 + 53). Es wurde keine Funktion gefunden, die
es „so nicht gibt".** Die Suche ist damit nicht gescheitert — sie hat eine belastbare Antwort
produziert: In diesem Feld ist Feature-Einzigartigkeit für ein Ein-Personen-Projekt nicht
erreichbar, weil jedes einzelne Feature innerhalb von Monaten als Paper, OSS-Paket oder
Produkt existiert.

Die ehrliche Konsequenz ist deshalb **keine vierte Runde mit denselben Frage**, sondern eine
Entscheidung:

1. **Wert statt Einzigartigkeit.** P2 (Hash-Kette + Warrant) bauen, weil es Isaacs eigenen
   Verfassungsprinzipien (`audit_relevant_actions`, `track_learning_provenance`) entspricht und
   Fehler sichtbar macht — nicht weil es neu ist. Neuheit ist kein Verkaufsargument mehr.
2. **Zweck statt Feature.** Die einzige haltbare Aussage lautet: *„Isaac bescheinigt auf dem
   Rechner des Besitzers, welche seiner eigenen Regeln und Erinnerungen etwas bewirkt haben —
   ohne Cloud, ohne Gateway, ohne TEE."* Das ist eine Aussage über Ort und Gegenstand der
   Bescheinigung. Sie ist überprüfbar, aber sie ist **kein Burggraben**, und sie sollte nie als
   „gibt es nicht" formuliert werden.
3. **Mission umschreiben.** „Einzigartige Features finden" ist nach 231 Einträgen als Auftrag
   beantwortet (Antwort: nein). Sinnvoll bleibt: Lücken schließen, die Isaac *für sich* braucht
   (P2 zuerst), und die 30-Minuten-Kadenz als Beobachtung weiterlaufen lassen, ohne
   Einzigartigkeitsanspruch.

---

## 4. Duplikate und Namenskollisionen

| Eintrag | Status |
|---|---|
| [AgentTrace (AjayMaan13)](https://github.com/AjayMaan13/AgentTrace) | **Namenskollision** mit Runde 1 „[AgentTrace (RLRA)]" — anderes Projekt (Fork/Debugger statt Trace-Format). In der Zeile markiert, nicht als Duplikat gezählt. |
| [Tracekit](https://arxiv.org/html/2609.35659) | bereits Runde 2 als Duplikat von Runde 1 markiert — hier **nicht** erneut geführt. |
| [Agent Flight Recorder](https://arxiv.org/html/2609.01931), [Trillian](https://github.com/google/trillian), [Rekor](https://github.com/sigstore/rekor), [witness](https://github.com/transparency-dev/witness), [RFC 9943/SCITT](https://datatracker.ietf.org/doc/rfc9943), [ImmuDB](https://github.com/codenotary/immudb), [agent-approval-gate](https://github.com/giladresisi/agent-approval-gate), [AgentLens](https://agentkitai.github.io/agentlens/compliance-evals.html) | Runde 2 — hier nur als Vergleich genannt, nicht gezählt. |
| [Langfuse](https://langfuse.com/), [Arize Phoenix + OpenInference](https://github.com/Arize-ai/phoenix), [Opik](https://github.com/comet-ml/opik), [MLflow](https://mlflow.org/), [W3C PROV-DM](https://www.w3.org/TR/prov-dm/), [OpenLineage](https://openlineage.io/) | Runde 2 — nicht erneut geführt, obwohl thematisch passend. |

---

## 5. Verifikation dieser Runde

**Geprüft:** alle 53 Einträge haben eine Quelle, die in dieser Runde tatsächlich gefunden wurde;
jede „Was es tatsächlich tut"-Zelle stammt aus dem Seitentext, nicht aus dem Projektmarketing.
Zwei tragende Quellen wurden **im Volltext** gelesen, weil die These an ihnen hängt:
[PoE](https://arxiv.org/html/2607.05397) (Invarianten `I1–I5a`, Garantien `G1–G5`, EAC-Bedingung,
Limitations „valid under contract ≠ safe", „replayable ≠ reproducible in the world") und
[NovaFabric](https://arxiv.org/html/2609.12582) (Capsule-Schema, DSSE/RFC-3161/Merkle, vier
Replay-Modi, Evidence Bundle, eigene Einschränkung „model-offline, 2/10 tool-lastige Workloads
abgeschlossen").

**Nicht geprüft:** Ob die Projekte zur Laufzeit das tun, was ihre Dokumentation sagt (nur Quellen
gelesen); Sternzahlen/Aktivität; ob PoE oder NovaFabric Quellcode veröffentlicht haben — beide
Papers beschreiben einen Prototyp, ein Repo wurde nicht verlinkt. Lizenzfragen wurden nur dort
geprüft, wo ein Vorschlag davon abhing (AgentReplay: MIT laut README).

**Nicht geändert:** kein Code, keine Runtime, keine Verfassung, kein Commit, kein Push.

---

## 6. Offene Entscheidung (eine, nicht vier)

Die Mission fragte nach Funktionen, die es „so nicht gibt". Runde 3 hat die letzte Kandidaten-
These beendet. Die Entscheidung, die jetzt ansteht, ist deshalb keine Feature-Auswahl mehr:

**Wird P2 (`decision_trace.py` + `audit.py`: Warrant-Feld, Hash-Kette, `verify_chain()`)
gebaut — als Korrektheits- und Audit-Gewinn, ausdrücklich ohne Neuheitsanspruch?**

Wenn ja: P2 zuerst, dann P1 (Wirkungszähler), dann P3 (Ablation mit Zertifikat) — in dieser
Reihenfolge, weil P1 sonst Evidenz in einen veränderbaren Trail schreibt und P3 ohne P2
`OBSERVED` nicht von `INFERRED` unterscheiden kann. Details:
[`docs/INTEGRATION_PROPOSALS_2026-11-30.md`](../docs/INTEGRATION_PROPOSALS_2026-11-30.md).
