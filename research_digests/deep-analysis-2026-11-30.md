# Isaac — Tiefenanalyse Open Source (2026-11-30)

**Auftrag:** 50+ Projekte im Detail prüfen, Ansätze und Verbesserungsvorschläge finden,
und beantworten, wo Isaac **wirklich** einzigartig sein kann.

**Methode:** Web-/GitHub-/Paper-Recherche plus Verifikation am Ist-Code
(`grep`/Reads in `audit.py`, `decision_trace.py`, `skills.py`, `tool_registry.py`,
`procedure_memory.py`, `forgetting_decay.py`, `self_model.py`, `constitution.py`, `evals/`).

**Status:** Recherche-Artefakt. **Kein** Code geändert, nichts committet, nichts deployed.
Kategorien nach `docs/SYSTEM_TAXONOMY.md` (A–E).

> **⚠️ Teilweise überholt durch Runde 2** ([`deep-analysis-2026-11-30-round2.md`](deep-analysis-2026-11-30-round2.md)).
> Die beiden Empfehlungen **U1** („Rule & Skill Efficacy Ledger") und **U3** (Hash-Chain-Audit)
> sind dort **widerlegt**: U1 ist Prior Art (claude-md-doctor, RuleReceipt, policyprop,
> Agent Immune System, ACE), U3 ebenso (Tracekit, Agent Flight Recorder,
> agent-approval-gate, AgentLens, Trillian/Rekor/SCITT). Auch U2 und U4 sind besetzt.
> Gültig bleibt dieses Dokument für Befunde, Code-Prüfungen und Vorschläge V1–V7;
> **nicht** gültig ist die Rangfolge in §6 („U1 zuerst"). Maßgeblich ist Runde 2.
>
> **⚠️ Ergänzend überholt durch Runde 3** ([`deep-analysis-2026-12-01-round3.md`](deep-analysis-2026-12-01-round3.md)).
> Runde 2 ließ eine These offen: „Hash-Kette über die *eigene* Aufzeichnung **plus
> Replay-Zertifikat**". Runde 3 hat auch diese **letzte These widerlegt** — PoE
> (arXiv 2607.05397, Execution Attestation Certificate), NovaFabric (arXiv 2609.12582,
> Run Capsule mit Replay und Evidence Bundle) und AgentReplay (MIT, bit-exaktes Replay),
> dazu CertPro und Reconciler für den Begriff „Zertifikat". Damit sind **alle** in §4
> genannten Kandidaten U1–U5 als Neuheit gefallen. Was bleibt, ist die
> Deployment-Eigenschaft „lokal, single-owner, stdlib-only" — kein Burggraben.
> Bilanz der drei Runden: 231 Einträge, keine gefundene Feature-Lücke.

---

## 0. Ehrliche Vorbemerkung zur 30-Minuten-Kadenz

Das Repo hat bereits einen 30-Minuten-Harvester: `.github/workflows/research-watch.yml`
(Cron `*/30 * * * *`) → `scripts/research_watch.py` → `research_digests/digest-*.md`,
lokal via `scripts/install_research_watch_scheduler.sh` (cron/systemd).

Was er tut: arXiv, OpenAlex, Hacker News, GitHub nach **Titeln/Abstracts** abfragen und
deduplizieren (`<!-- id:… -->`). Was er **per Design nicht** tut (`research_digests/README.md`:
„Keine Bewertung"): die 50 Projekte *im Detail* gegen die Einzigartigkeitsfrage prüfen.
Genau diese Schicht fehlt — und sie ist der Inhalt dieses Dokuments.

Zwei Grenzen, die ich nicht überspielen will:

1. **Ob der Workflow aktiv ist, kann ich nicht prüfen.** `docs/RESEARCH_WATCH.md` §2 verlangt
   eine einmalige Owner-Aktivierung (Settings → Actions → General). Ohne sie läuft kein Cron.
2. **Ich kann mich nicht alle 30 Minuten selbst wecken.** Ich werde durch Nachrichten
   ausgelöst; es gibt keinen Selbst-Scheduler. Ein 30-Minuten-**Sammel**lauf ist automatisierbar,
   ein 30-Minuten-**Urteil**lauf braucht einen Agenten-Turn. Praktischer Umgang: Abschnitt 8.

---

## 1. Was am Markt bereits gelöst ist (keine falschen Einzigartigkeits-Claims)

Bevor „unique" diskutiert wird: diese Felder sind **gesättigt**. Wer hier Einzigartigkeit
behauptet, wird widerlegt.

| Feld | Stand | Konsequenz für Isaac |
|------|-------|----------------------|
| Memory-Layer | >20 ernsthafte Projekte (Mem0, Letta, Zep/Graphiti, Cognee, memlocal, remembrane, …) | Ein weiterer Memory-Stack wäre **nicht** neu |
| Tracing/Audit | Tracekit, AgentTrace, AuditWeave, AgentProvenance, PROV-AGENT, LEDGER | „Wir haben Traces" ist kein Alleinstellungsmerkmal |
| Sandboxing | Sandlock, srt, Landrun, nono, E2B, microsandbox, Wassette | Capability-Sandbox nachbauen = verlorene Zeit |
| Prompt-Optimierung | DSPy, GEPA, TextGrad, OPRO | DSPy-Muster sind in Isaac bereits notiert (Pattern 8) |
| MCP-Security | mcp-scan, Snyk agent-scan, Cisco MCP Scanner, MCP Armor | Scannen ist gelöst; Isaac braucht es nicht neu |
| Persönliche Assistenten | Khoj, Leon, Open WebUI, AnythingLLM, LibreChat, Jan | UI/Connector-Rennen ist nicht Isaacs Rennen |

**Der wichtigste Fund dieser Recherche — der nächste Nachbar:**
[partage.ai „The Machine"](https://partage.ai/en/) hat *geschriebene Verfassung mit
ratifizierten Präzedenzfällen, Consent-Gate vor jeder Mutation, append-only Hash-Chain-Audit,
Agenten-„Citizenship" mit Entzug*. Das ist konzeptionell sehr nah an Isaacs
`constitution.py` + `audit.py` + `privilege.py`.

**Folge:** „Verfassung + Audit" allein ist **kein** Alleinstellungsmerkmal mehr. Isaacs
Differenzierung muss woanders liegen (Abschnitt 4) — nicht in der Existenz der Governance,
sondern in dem, was sie über sich selbst **messbar** macht.

---

## 2. Die fünf belegten Lücken (Paper-Evidenz)

1. **Ein Agenten-Trace ist ein Selbstbericht, keine Audit-Evidenz.**
   *Your agent's logs are a self-report* (sgit.ai, 2026-10) und *From Agent Traces to Trust*
   (arXiv 2606.04990): Trace-Assurance — Schutz gegen nachträgliche Veränderung — ist dort
   ausdrücklich „the least developed attribute in the works reviewed".
2. **Kausalität braucht Ausführung, nicht Lektüre.**
   arXiv 2611.05650: „a claim attributing an agent's behavior to its history should carry
   intervention-verified evidence"; Survey 2606.04990: „Depend-on is Inferred only … counterfactual
   dependence requires replay, ablation, or information-flow tracking".
3. **Regeln und Skills verrotten lautlos.**
   *Rules as Files* (2026-09): „nothing errors, the rule simply stops firing".
   *Guardrails Beat Guidance* (arXiv 2604.11088) misst per Ablation an 18 Regeln:
   **3 shaping, 4 distorting, 11 inert**.
4. **Skill-Relevanz ≠ Skill-Nutzen.**
   *Not All Skills Help* / `Assay` (arXiv 2606.15390) braucht **per-Skill-Kausalattribution**;
   *Library Drift* (2605.19576) verfolgt `ĉ(s)=(successes−failures)/trials`.
5. **Erklärte vs. belegte Absicht muss getrennt bleiben.**
   Decision-Point-Ledgers (2026-09) fordern ein Feld `Epistemics:
   observed/reported/inferred/disputed/unknown`. Genau das ist Isaacs Prinzip
   „Keine inferierte Kausal-Erklärung ohne Verifikation als Fakt" — aber **ohne Schema-Feld**.

---

## 3. Projekt-Inventar (72 Projekte, nach Thema)

Legende Isaac-Status: ✅ vorhanden · 🟡 teilweise · ❌ fehlt ·
⛔ bewusst nicht (Anti-Liste)

### 3.1 Memory, Vergessen, Konsolidierung

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [Letta / MemGPT](https://github.com/letta-ai/letta) | selbst-editierende Memory-Blöcke, archival/recall, Sleep-Time-Compute | 🟡 Adapter (`external_memory/`) | Muster da, kein Import |
| [Mem0](https://github.com/mem0ai/mem0) | extrahierte Fakten + Entitäten | 🟡 Adapter | so |
| [Zep / Graphiti](https://github.com/getzep/graphiti) | temporaler Graph, Validity-Windows, bi-temporal | ✅ Muster (`goal_latest` > `goal_progress`) | erledigt |
| [Cognee](https://github.com/topoteretes/cognee) | Graph-Memory remember/recall | 🟡 Adapter | so |
| [memlocal](https://github.com/memlocal/memlocal_core) | 8 Memory-Typen, CozoDB, Atkinson-Shiffrin, on-device | 🟡 Typen ähnlich | Typologie abgleichen |
| [Companion Memory](https://docs.ci.computer/docs/companion-memory/architecture) | eine Tabelle + Graph + pgvector, local-first | ❌ | beobachten |
| [remembrane](https://github.com/satyasairay/remembrane) | 1 SQLite, exakte Hybrid-Recall, **Time-Travel-Journal**, Konflikt-Erkennung, **Salienz aus Task-Erfolg** | 🟡 `forgetting_decay.py` | **stärkstes Einzelmuster: Salienz aus Outcome** |
| [localmem](https://github.com/jordanaftermidnight/localmem) | Namespaces, Behaviour-Graphs, L0–L3 Wake-up-Context | 🟡 `build_retrieval_context` | L0–L3 als Budget-Idee |
| [memorix](https://github.com/AVIDS2/memorix) | begrenztes „Workset" + Receipts | ❌ | klein, lesenswert |
| [SuperLocalMemory](https://github.com/qualixar/superlocalmemory) | Admission, Redaction, Consolidation, Answer-Gate | 🟡 teils | Admission-Gate prüfen |
| [link](https://github.com/gowtham0992/link) | Markdown-Wiki als Memory, reviewbare Memories | ❌ | ⛔ zweiter Store |
| [realMemory](https://github.com/re-obscura/realMemory) | novelty-gated writes, Trace-Decay, STDP-artige Plastizität | 🟡 teils | Novelty-Gate klein |
| [hermes-dreaming](https://github.com/itpartypattaya/hermes-dreaming) | nächtliche **deterministische** Konsolidierung, Korroboration über Tage | ❌ | **deterministisch = Isaac-tauglich** |
| [mnemo](https://github.com/StochasticEntropy/mnemo) | L0 → Hub → Leaf ≤3 Reads, Dream-Mode, sanitisierende Promotion | ❌ | Navigations-Budget |
| [dream-memory](https://github.com/shubhamdusane/dream-memory) | Orient → Gather → Consolidate → Prune | ❌ | Phasen-Namen brauchbar |
| [agentdream](https://github.com/mvplab-ai/agentdream) | Sleep-Consolidation mit **zitierten** Korrekturen + Diff/Accept | ❌ | Zitatpflicht wie `memory-curation` |
| [engram](https://github.com/zlxi02/engram) | episodische Buffer, Cue-Retrieval, Sleep-Consolidation | 🟡 | so |
| [agentric](https://github.com/vikasprogrammer/agentric) | Dreaming + Gardener, Salienz aus Audit-Stream (Friction/Effort) | ❌ | **Salienz aus Audit** |
| [agent-memory (tahasiddiquii)](https://github.com/tahasiddiquii/agent-memory) | relevance+recency+importance, Decay, strukturelle Isolation | 🟡 | Ranking-Formel |
| [agent-memory (smysle)](https://github.com/smysle/agent-memory) | Journal/Consolidate/Recall, Provenance, Archive-on-Eviction | 🟡 `forgetting_decay` archiviert | so |
| [MemoryOS](https://github.com/BAI-LAB/MemoryOS) | hierarchische Memory-OS | ❌ | ⛔ zweiter Stack |
| [MemMachine](https://github.com/MemMachine/MemMachine) · [mnemos](https://github.com/ncz-os/mnemos) | Memory-Runtime | ❌ | ⛔ Runtime-Ersatz |

### 3.2 Trace, Provenance, Audit

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [Tracekit](https://arxiv.org/html/2609.35659) | **hash-chained Ledger + externe Anker**, Intent/Self-Report/Action getrennt | ❌ **kein Hashing in `audit.py`/`decision_trace.py`** | **Pflichtlektüre, Lücke** |
| [AuditWeave](https://arxiv.org/html/2607.09682) | append-only hash-chained Ledger, auditor-navigierbar | ❌ | bestätigt Lücke |
| [AgentTrace (RLRA)](https://github.com/canis-minor/agenttrace) | **kausaler Ausführungsgraph**, nicht flaches Log | 🟡 `DecisionTrace` = lineare Sequenz | Graph-Erweiterung später |
| [Causal Agent Replay](https://arxiv.org/html/2606.08275v1) | SCM + `do(·)` + Shapley über Schritte | ❌ | **Counterfactual-Replay** |
| [traceforge](https://github.com/ElijahUmana/traceforge) | Lifecycle-Events → Neo4j, Step-Hashes, Poison-Tool-Suche | ❌ | Cypher-Fragen als Vorbild |
| [AgentProvenance](https://github.com/ByteYellow/AgentProvenance) | Intent + App-Kontext + Runtime-Telemetrie (eBPF) | ❌ | zu schwer für lokal |
| [AgentDebugX](https://aclanthology.org/2026.emnlp-demos.52.pdf) | portable `AgentTrajectory`, Framework-Adapter | ❌ | Portabilität |
| [LEDGER](https://arxiv.org/html/2608.18398) | Claim-to-Evidence-Trace-Graph | 🟡 | Claims als Knoten |
| [PROV-AGENT](https://arxiv.org/html/2508.02866) | Lineage bis zur ersten Eingabe (Q1–Q5) | 🟡 | Fragenkatalog Q1–Q5 übernehmen |
| [OTel GenAI-Semconv](https://opentelemetry.io/) | Standard-Spans/Attribute | 🟡 `to_portable_export` | so |
| [Decision-Point Ledgers](https://pys8vc40ox3z7qxp.public.blob.vercel-storage.com/files/0b404829eb9403f4-8f9f81dc-4b1b-4d80-99e5-841ef042b557-Decision-Point_Ledgers_Apart_Sprint.pdf) | 6 Feldgruppen inkl. **Epistemics** | 🟡 Prinzip, ❌ Feld | **billigste große Verbesserung** |
| [partage.ai](https://partage.ai/en/) | Verfassung + Präzedenzien + Consent-Gate + Hash-Chain | 🟡 Konzept, ❌ Chain | Nachbar, siehe §1 |

### 3.3 Governance, Sandbox, MCP-Security

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [NeMo Guardrails](https://github.com/NVIDIA-NeMo/Guardrails) | deklarative Policies, Input/Output/Tool-Checks | 🟡 `constitution` + `tool_policy` | ⛔ nicht als Layer |
| [Strands Box + Dogwood](https://strandsagents.com/blog/strands-box-the-big-picture) | OS-Sandbox + **semantische Policy-Sprache** | 🟡 `security_policy.py` | Idee: semantische Tool-Policy |
| [Sandlock](https://github.com/multikernel/sandlock) | Landlock+seccomp, ~5 ms, kein root, COW | ❌ | falls Sandbox je nötig |
| [Anthropic srt](https://github.com/anthropics/sandbox-runtime) | bwrap/sandbox-exec + Netz-Proxy-Filter | ❌ | dito |
| [nono](https://github.com/nolabs-ai/nono) | Policy pro Tool-Invocation, Credential-Routen | ❌ | Capability pro Aufruf |
| Landrun · Greywall · Fence | unprivilegierte Prozess-Jails | ❌ | beobachten |
| [E2B](https://github.com/e2b-dev/E2B) · microsandbox | Firecracker-MicroVMs | ❌ | ⛔ Cloud-Last |
| [Wassette](https://opensource.microsoft.com/blog/2025/08/06/introducing-wassette-webassembly-based-tools-for-ai-agents) | Wasm-Components + deny-by-default Capabilities | ❌ | starkes Vorbild für Tool-Isolation |
| [destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard) | blockt destruktive Shell/Git-Kommandos **vor** Ausführung | 🟡 `_constitution_gate_shell` | Muster teilweise da |
| [goclaw](https://github.com/nextlevelbuilder/goclaw) | 5-Layer-Security, Multi-Tenant | ❌ | ⛔ |
| [mcp-scan (Invariant)](https://github.com/invariantlabs-ai/mcp-scan) · [Snyk agent-scan](https://github.com/snyk/agent-scan) · [Cisco MCP Scanner](https://github.com/cisco-ai-defense/mcp-scanner) · [MCP Armor](https://github.com/aira-security/mcp-armor) · [AgentDefenders mcp-scan](https://github.com/AgentDefenders/mcp-scan) | Tool-Poisoning, Rug-Pull, Shadowing, **Tool-Pinning per Hash** | ❌ | **Tool-Pinning ist billig und passt zu C2** |
| [OWASP MCP Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html) | ganzen Schema als Injection-Fläche behandeln, Hashes über `inputSchema`+`annotations` | ❌ | Checkliste für `mcp_registry` |
| [Agent Accountability Harness](https://pmcavallo.github.io/accountability-harness) | **Reversibilitäts-Deklaration pro Tool**, Scope-Fingerprint im Log, fail-closed | 🟡 nur Prinzip `favor_reversible_changes` | **starkes kleines Muster** |

### 3.4 Selbstverbesserung, Ziele, Skills

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [DSPy](https://github.com/stanfordnlp/dspy) · [GEPA](https://github.com/gepa-ai/gepa) | compile gegen Metrik; Reflexion über Traces | 🟡 Pattern 8 | so |
| [TextGrad](https://github.com/zou-group/textgrad) | „Gradienten" in Text | ❌ | statisch seit 2025 |
| [Reflexion](https://arxiv.org/abs/2303.11366) | episodischer Reflexions-Buffer | 🟡 `reflection.py` | so |
| [SEAL](https://github.com/Continual-Intelligence/SEAL) · [DGM](https://github.com/jennyzzt/dgm) · AlphaEvolve | Gewichts-/Code-Selbstmodifikation, Archiv-Lineage | ❌ | ⛔ ohne Owner-Freigabe |
| [Voyager](https://github.com/MineDojo/Voyager) | automatisches Curriculum + **wachsende Skill-Library** | 🟡 `skills/` statisch | Skill-Zuwachs geordnet |
| [Odyssey](https://ijcai.org/proceedings/2025/0022.pdf) | Planner-Actor-Critic, komponierbare Skills | 🟡 `decomposer` | so |
| [SELFGOAL](https://goaltree.github.io/) | GoalTree: Search + Decomposition | 🟡 `goal_store` | so |
| [OpenKAGE](https://arxiv.org/html/2611.24302v1) | Zielgenerierung im Aktionsloop statt Curriculum-Modul | 🟡 `motivation` | nah an S0–S4 |
| [goal-driven](https://github.com/lidangzzz/goal-driven) · [autogoals](https://github.com/ozankasikci/autogoals) | Stop-Kriterien, Goal-as-Contract | ✅ umgesetzt | erledigt |
| [agent-intrinsic-drive](https://github.com/Sheetaa/agent-intrinsic-drive) | `state.yaml`: Goals, Scores, Streaks, Reasoning-Anchors | 🟡 `self_model` + `goal_store` | Anker-Idee |
| [Assay](https://arxiv.org/html/2606.15390) | **per-Skill-Kausalattribution** via randomisiertes Masking | ❌ | **Kern von U1** |
| [Library Drift](https://arxiv.org/html/2605.19576v3) | `ĉ(s)` pro Skill, Critic-Verdikt helped/hurt/neutral | ❌ | **Kern von U1** |
| [SkillGuard](https://arxiv.org/html/2605.10990) | Skill-Drift = Contract-Verletzung, Precision-first | ❌ | später |
| [Guardrails Beat Guidance](https://arxiv.org/html/2604.11088) | Regel-Ablation: 3 shaping / 4 distorting / 11 inert | ❌ | **Rechtfertigung für U1** |
| [Rules as Files](https://tonydzi.github.io/papers/rules-as-files.pdf) | Regel-Verfall, Precedence, Declined-Decisions-Journal | 🟡 `AGENTS.md` | Verfalls-These |

### 3.5 Kognitive Architektur, Selbstmodell, Active Inference

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [Soar](https://github.com/SoarGroup/Soar) | Impasse-getriebene Subgoaling, Chunking | 🟡 `decomposer` | Impasse-Begriff |
| [ACT-R / pyactr](https://github.com/jakdot/pyactr) | typisierte Buffer, Activation, Production-Utility | 🟡 | **Utility ≈ Skill-Nutzen** |
| [pyClarion](https://github.com/cmekik/pyClarion) | neuro-symbolisch, explizite Zeitsteuerung | ❌ | ⛔ Komplexität |
| LIDA | Global Workspace + Cognitive Cycle | 🟡 Trace-Phasen | Begriffsklärung |
| [OpenCog Hyperon / AtomSpace](https://github.com/opencog/atomspace) | Metagraph-Wissensbasis, attentional focus | ❌ | ⛔ |
| [Global-Workspace-Agents](https://github.com/giansha/Global-Workspace-Agents) | Cognitive Tick: Perceive→Think→Arbitrate→Update, Entropie-Drive | 🟡 Pipeline ähnlich | Tick-Sprache |
| [pymdp](https://github.com/infer-actively/pymdp) · [cpomdp](https://github.com/inferogenesis/cpomdp) · [pymcp](https://github.com/ActiveInferenceInstitute/pymcp) · [AII cognitive](https://github.com/ActiveInferenceInstitute/cognitive) · PyAIF | Active Inference, EFE, generative Modelle | ❌ | ⛔ kein Executor-Ersatz |
| [DreamerV3](https://github.com/danijar/dreamerv3) · [DAIf](https://github.com/keio-crl/DAIf-TemporallyHierarchicalWM) · ObjectJEPA | Weltmodelle, latente Rollouts | ❌ | ⛔ Track R |
| [Lyra self-knowledge](https://github.com/DiscoveryResearch/lyra) | IntrospectionEngine + geplante Unsicherheits-Pipeline | 🟡 `self_model` | Ehrlichkeits-Vorbild |
| [MetaCogAgent](https://arxiv.org/html/2605.17292) | Selbst-Einschätzung → Delegation → Capability-Boundary-Learning | 🟡 | Kompetenzprofil |
| [DiSRouter](https://arxiv.org/html/2510.19208v2) | „reject"-Verhalten als Routing | 🟡 `relay`-Fallback | Reject-Semantik |
| SARSI | maschinenlesbares Selbstmodell (Identity/Goals/Competence/Uncertainty) | 🟡 `self_model.json` | Feldvergleich |
| [SMART](https://arxiv.org/html/2502.11435v2) · [AgentAbstain](https://arxiv.org/html/2607.10059v1) | Tool-Overuse / „wann nicht handeln" | 🟡 A–G-Fälle | **Restraint-Metrik** |

### 3.6 Code-Kontext, Assistenten, Eval, Infra

| Projekt | Mechanismus | Isaac-Status | Urteil |
|---|---|---|---|
| [Aider](https://github.com/Aider-AI/aider) | RepoMap (tree-sitter + PageRank), SEARCH/REPLACE | ✅ nativ (`repo_map.py`, `code_edit.py`) | erledigt |
| [repomap-cli](https://github.com/uqeu/repomap-cli) · [repo-mapper](https://github.com/mackenney/repo-mapper) · [atlas](https://github.com/fkenmar/atlas) | RepoMap ohne Aider, py-ast-Variante | 🟡 v1 = stdlib-ast | bestätigt Isaacs Weg |
| [codebase-index](https://github.com/denfry/codebase-index) | Find/Trace/Predict, Unsicherheit pro Antwort | ❌ | „graph doesn't know" vs „nothing references" |
| [agentmap](https://github.com/raymondchins/agentmap) · cgraphy | Compiler-genaue Auflösung, Co-Change-Edges | ❌ | Git-History-Kanten! |
| [Khoj](https://github.com/khoj-ai/khoj) | persönliche Wissensbasis, Multi-Client | ❌ | ⛔ UI-Rennen |
| [Leon](https://github.com/leon-ai/leon) | Skills→Actions→Tools, **kompaktes Selbstmodell + bounded proactive pulse** | 🟡 nah | nächster OSS-Nachbar nach partage |
| [Open WebUI](https://github.com/open-webui/open-webui) · [AnythingLLM](https://github.com/Mintplex-Labs/anything-llm) · [LibreChat](https://github.com/danny-avila/LibreChat) · [Jan](https://github.com/janhq/jan) · PyGPT | Chat-Frontends, Multi-User, RAG | ❌ | ⛔ |
| [promptfoo](https://github.com/promptfoo/promptfoo) · [DeepEval](https://github.com/confident-ai/deepeval) · [Inspect](https://inspect.aisi.org.uk/) · [Ragas](https://github.com/explodinggradients/ragas) · lm-eval-harness | Eval-Frameworks, Tool-Correctness | 🟡 `evals/` | ⛔ kein Framework-Import |
| [τ²-bench](https://github.com/sierra-research/tau2-bench) · [OSWorld](https://os-world.github.io/) · [ToolFailBench](https://arxiv.org/html/2607.04686) · [AgentAtlas](https://arxiv.org/html/2605.20530) | Task-Erfolg vs. Kontroll-Labels (act/ask/refuse/stop/recover) | 🟡 A–G | **AgentAtlas-Achsen** |
| [LiteLLM](https://docs.litellm.ai/docs/proxy/reliability) · [Olla](https://github.com/thushan/olla) · [llm-relay](https://github.com/chehatm/llm-relay) · [local-model-router](https://github.com/adam10890/local-model-router) | Fallback, Circuit-Breaker, weighted failover | 🟡 `relay.py` | Circuit-Breaker klein |
| [Rapid-MLX](https://github.com/raullenchai/Rapid-MLX) · [OGAM](https://github.com/off-grid-ai/OGAM) · [openset-llm](https://github.com/opensetlabs/openset-llm) · [Atomic-Chat](https://github.com/AtomicBot-ai/Atomic-Chat) · vLLM · SGLang | lokale Inferenz | 🟡 `ACTIVE_PROVIDER=local` | so |

---

## 4. Wo Isaac einzigartig sein kann (5 Kandidaten, gerankt)

Bewertungsmaßstab: (a) existiert es so am Markt? (b) passt es zur Pipeline und zu den
Ownership-Regeln? (c) ist es klein, deterministisch, testbar? (d) verletzt es die Do-NOT-Liste?

### U1 — „Rule & Skill Efficacy Ledger" (Empfehlung #1) — ⚠️ **widerlegt in Runde 2**

> **Nachtrag (Runde 2):** Die hier behauptete Marktlücke existiert nicht. Zähler pro eigener
> Regel/Skill sind Prior Art — siehe [`deep-analysis-2026-11-30-round2.md`](deep-analysis-2026-11-30-round2.md) §1.
> Der Abschnitt bleibt als Zeitdokument stehen; die Empfehlung „U1 zuerst" gilt **nicht** mehr.

**Befund aus dem Code:** `tool_registry.ToolEntry` hat `trust`, `success_count`,
`failure_count`, `last_status`. `skills.py` → `Skill` hat **nur** `name`, `description`,
`body`, `version`. Isaac vertraut seinen Werkzeugen und **kann seine eigenen Regeln nicht messen.**

**Marktlage:** Das Problem ist publiziert (Rules as Files: „the rule simply stops firing";
Guardrails Beat Guidance: 11 von 18 Regeln inert), die Lösung existiert nur als
Forschung (Assay, Library Drift) oder für fremde Skill-Libraries — **nicht** als stehende,
owner-sichtbare Kennzahl eines persönlichen Kerns über `AGENTS.md` + `skills/` + Procedure Memory.

**Kleinste sichere Form:** reine Beobachtung (Kategorie **C**). Pro Kontext-Injektion
`skill_name` + `task_id` + Ergebnis-Score protokollieren; `ĉ(s)=(succ−fail)/trials`;
`status:skills` zeigt shaping/inert/distorting. Kein Prompt-Eingriff, keine Kernel-Mutation,
keine LLM-Kosten. Vorbild ist `memory_usage.py` (existiert schon als Zähler-Muster).
**Do-NOT beachtet:** keine Auto-Deaktivierung, kein Auto-Tuning aus Zählern.

### U2 — „Epistemic Warrant" auf Trace und Fakt (Empfehlung #2)

**Befund:** `constitution.py` hat `truth_over_pleasing` und
`separate_fact_hypothesis_memory_directive` — deklarativ. `TraceEntry` hat
`sequence, ts, phase, event, data, event_id` — **kein** Warrant-Feld. `grep epistemic|observed|inferred`
in `decision_trace.py`/`audit.py`: leer.

**Marktlage:** Feld `Epistemics` ist in Decision-Point-Ledgers gefordert, Seam formuliert
„required epistemic states", der Survey verlangt „Declared vs recorded" — aber kein
personal Kernel erzwingt es strukturell.

**Kleinste sichere Form:** `warrant ∈ {observed, reported, inferred, disputed, unknown}` als
additives Feld; Regel: `inferred` darf **nicht** ohne Evidenzquelle zum Fakt werden.
Damit wird ein bestehendes Verfassungsprinzip **mechanisch** statt nur rhetorisch.
Kategorie **A** — braucht Owner-Freigabe, weil Memory-Typing betroffen ist.

### U3 — Audit als *Zustand*, nicht Selbstbericht (Voraussetzung, nicht Unique) — ⚠️ **als Neuheit widerlegt (Runde 2)**

> **Nachtrag (Runde 2):** Hier stand „gelöst von Tracekit/AuditWeave/partage", ohne Belege.
> Runde 2 hat die Belege nachgeliefert (Tracekit, Agent Flight Recorder, agent-approval-gate,
> AgentLens, Trillian/Rekor/SCITT) — U3 ist damit **als Einzigartigkeits-Kandidat widerlegt**.
> Als *Voraussetzung* (jede Audit-Aussage hängt daran) bleibt U3 gültig; als Neuheit nicht.
> Siehe [`deep-analysis-2026-11-30-round2.md`](deep-analysis-2026-11-30-round2.md) §1.

**Befund:** kein `hashlib`/`sha256`/`prev_hash`/`chain` in `audit.py` und `decision_trace.py`.
Damit ist der Audit-Trail nach heutigem Stand veränderbar = Selbstbericht (Paper §2.1).

**Marktlage:** gelöst von Tracekit/AuditWeave/partage → **nicht einzigartig**.
Aber: jede Isaacs-Aussage „nachweisbar, auditierbar" hängt daran. **Precondition für U1/U2/U5.**

**Kleinste sichere Form:** `prev_hash` + `sha256` pro Eintrag, `verify_chain()`, optional
Tages-Anker (Hash in Datei/Commit). stdlib only, Kategorie **C**.

### U4 — Counterfactual Memory Audit (höchster Neuheitswert, höchster Aufwand)

**Befund:** `evals/replay_eval.py` ist A–G-**Routing**-Replay (deterministisch), **kein**
Counterfactual-Replay. `grep counterfactual|what_if|would_have` → leer.

**Marktlage:** ConMem (Memory-Attributions-Audit: utility/unnecessary/neutral/risk),
Causal Agent Replay, executed-counterfactual-Standard — alles Forschung, nichts davon
in einem lokalen Personal-Kernel.

**Form:** DecisionTrace mit/ohne Memory-Item erneut auswerten und festhalten, ob Strategie
oder Antwort kippt → „hat diese Erinnerung je etwas bewirkt?". Kategorie **E→A**.
Isaac hat die Bausteine (Trace + Replay-Harness) bereits — das ist der glaubwürdigste
Einzigartigkeits-Kandidat, aber der teuerste.

### U5 — Reversibilitäts-Vertrag pro Tool

**Befund:** `constitution.py` Prinzip `favor_reversible_changes` — nicht durchgesetzt;
`grep reversib` findet nur Prinzip + Kommentar.

**Marktlage:** Accountability Harness (reversible/compensable/irreversible, fail-closed).
Klein, aber vorhanden → „selten", nicht „unique".

**Form:** `reversibility` in `ToolEntry.metadata`, Pflicht für Write-Tools, fehlende
Deklaration = Report-Lücke. Kategorie **B/A**.

### Nicht empfohlen (bewusst)

- Zweiter Memory-Stack (MemoryOS, MemMachine, mnemos, link) — ⛔ Do-NOT.
- MCP-Subagent-Expansion, Dashboard-Redesign, Cloud-first — ⛔ Do-NOT.
- Framework-Import (LangGraph, CrewAI, OpenHands, NeMo) — ⛔ Anti-Liste.
- SNN/Weltmodelle/Active Inference als Executor — ⛔ Track R.
- **Trust-Modell gegen den Owner** (AWS „graduated autonomy" ist verlockend):
  `self_model.relationship_state.owner_trust = 0.5` existiert deklarativ. Eine
  evidenzgetriebene Autonomie-Stufung wäre naheliegend, verstößt aber gegen
  „trust modeling (gegen Owner)". **Nur mit expliziter Owner-Freigabe.**

---

## 5. Verbesserungsvorschläge ohne Neuheitsanspruch (billig, sofort sinnvoll)

| # | Vorschlag | Modul | Kat. | Aufwand |
|---|---|---|---|---|
| V1 | Tool-Pinning per Hash über das ganze Schema (`inputSchema`+`annotations`) | `mcp_registry.py` | B | S |
| V2 | `Epistemics`-Feld in Trace-Einträgen (Vorstufe zu U2, nur Trace) | `decision_trace.py` | C | S |
| V3 | Circuit-Breaker pro Provider (LiteLLM/Olla-Muster) | `relay.py` | B | S |
| V4 | `ĉ(s)`-Zähler nur für Procedure Memory (Vorstufe zu U1) | `procedure_memory.py` | C | S |
| V5 | Co-Change-Kanten aus Git-History im RepoMap-Ranking | `repo_map.py` | B | M |
| V6 | „Graph doesn't know" vs. „nothing references" in RepoMap-Output | `repo_map.py` | B | S |
| V7 | A–G um AgentAbstain-Kriterien erweitern (refuse/ask/stop als eigene Labels) | `evals/replay_eval.py` | E | S |

---

## 6. Empfehlung

> **Nachtrag (Runde 2):** Die Reihenfolge 1–2 ist überholt. U1 ist Prior Art (Runde 2 §1),
> U3 ist Voraussetzung geblieben, aber keine Neuheit. Maßgeblich ist die Reihenfolge
> **P2 → P1 → P3** aus [`docs/INTEGRATION_PROPOSALS_2026-11-30.md`](../docs/INTEGRATION_PROPOSALS_2026-11-30.md) §„Reihenfolge und Abhängigkeiten".
>
> **Nachtrag (Runde 3):** Auch die letzte Begründung dieses Abschnitts („einzigartig durch
> evidenzbasierte Selbstmessung unter einer Verfassung") trägt nicht mehr. Runde 3 hat die
> Kette über die eigene Aufzeichnung **plus Replay-Zertifikat** widerlegt (PoE, NovaFabric,
> AgentReplay; siehe [`Runde 3 §1`](deep-analysis-2026-12-01-round3.md)). Die Empfehlung
> bleibt als **Korrektheits- und Audit-Gewinn** richtig, nicht als Einzigartigkeit.

1. **U1 zuerst.** Billig, deterministisch, Kategorie C, keine Do-NOT-Verletzung, und es
   beantwortet eine Frage, die Isaacs eigenes Repo offen lässt: *welche meiner Regeln wirken?*
2. **U3 als Voraussetzung** mitziehen — sonst bleibt jede Audit-Aussage Selbstbericht.
3. **U2 danach**, mit Owner-Freigabe (Memory-Typing).
4. **U4 nur als eigenes Vorhaben** mit Eval-Contract; nicht „nebenbei".
5. **U5 optional.**

Damit wäre Isaac nicht durch „Verfassung" einzigartig (das hat partage), sondern durch
**evidenzbasierte Selbstmessung unter einer Verfassung**: es kann zeigen, welche seiner
Regeln und Erinnerungen tatsächlich etwas bewirkt haben — und welche nur Kontext kosten.

---

## 7. Was ich geprüft habe / nicht geprüft habe

**Geprüft (am Code):** Vorhandensein von Hash-Chaining in `audit.py`/`decision_trace.py`
(negativ), Reversibilitäts-Feldern (nur Prinzip), Skill-Metriken (keine), Counterfactual-Replay
(keine), `TracePhase`-Set (12 Phasen), `ToolEntry`-Felder (trust/counts), `Skill`-Felder
(name/description/body/version), `evals/replay_eval.py` = Routing-Replay, `forgetting_decay`
(7/14 Tage, Archiv statt Löschen), `constitution` (immutable Prinzipien + Prioritäten).

**Nicht geprüft:** ob der GH-Action-Cron aktiv ist (Repo-Settings, für mich unsichtbar);
Star-Zahlen/Branch-Aktivität der Projekte im Einzelfall; ob Isaac-Module zur Laufzeit das
tun, was ihre Docstrings sagen (nur Code gelesen, nichts ausgeführt); Lizenzen der
genannten Projekte im Detail (vor jeder Übernahme prüfen).

**Geändert:** nur diese Datei. Kein Code, kein Commit, kein Deploy.

---

## 8. Zur Kadenz (ehrlich)

| Was | Wer | Takt | Status |
|---|---|---|---|
| Roh-Sammlung (arXiv/OpenAlex/HN/GitHub) | `scripts/research_watch.py` | 30 min via GH Action / cron | **braucht Owner-Aktivierung** |
| Bewertung gegen Einzigartigkeitsfrage | Agenten-Turn (dieses Dokument) | pro Nachricht | **nicht selbst-schedulbar** |
| Deterministischer Relevanz-Vorfilter | wäre neu zu bauen | 30 min | Option, nicht gebaut |

Praktikabler Ablauf: Der Harvester sammelt weiter; bei jedem Owner-Turn arbeite ich den
neuen Digest-Stapel ab und schreibe `deep-analysis-<datum>.md` fort. Wenn ein
**unbeaufsichtigter** 30-Minuten-*Urteil*lauf gewünscht ist, ist der einzige ehrliche Weg
ein deterministischer Vorfilter (Keyword-/Signal-Scoring → kurze Kandidatenliste), weil
ohne Modellaufruf kein echtes Urteil entsteht. Das wäre ein eigener, freigabepflichtiger Schritt.

## 9. Offene Owner-Entscheidungen

> **Nachtrag (Runde 2):** Fragen 1 und 2 sind in Runde 2 neu gestellt (P2-Freigabe zuerst).
>
> **Nachtrag (Runde 3):** Von den vier Fragen bleibt **eine** offen: die P2-Freigabe
> (`decision_trace.py` + `audit.py`). Runde 3 hat die letzte Positionierungs-These
> (Hash-Kette + Replay-Zertifikat) widerlegt — siehe
> [`Runde 3 §6`](deep-analysis-2026-12-01-round3.md). Fragen 1, 2 und 3 sind damit
> Entscheidungen über Korrektheit, nicht über Neuheit.

1. **U1 jetzt starten?** (Kategorie C, klein, keine Verfassungsfrage)
2. **U2/U3 freigeben?** Beide berühren Non-Touch-Regionen (Memory-Typing, Audit-Schema).
3. **U4 als eigenes Vorhaben** mit Eval-Contract aufsetzen — oder vertagen?
4. **Autonomie-Stufung** (AWS-Muster): bleibt bei „nein" ohne explizite Freigabe?
