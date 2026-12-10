# Isaac — Tiefenanalyse Runde 2 (2026-11-30, zweite Runde)

**Auftrag:** ≥50 Projekte, die in `deep-analysis-2026-11-30.md` (83 Projekte) **nicht**
vorkamen, gegen die vier belegten Lücken prüfen; höchstens drei Integrationsvorschläge;
**Prior-Art-Nachweis** für die angestrebte einzigartige Kombination.

**Status:** Research-/Design-Artefakt. Keine Runtime-, Verfassungs- oder Code-Änderung,
kein Commit, kein Push.

**Details zu den Vorschlägen:** [`docs/INTEGRATION_PROPOSALS_2026-11-30.md`](../docs/INTEGRATION_PROPOSALS_2026-11-30.md)

> **⚠️ Ergänzend überholt durch Runde 3** ([`deep-analysis-2026-12-01-round3.md`](deep-analysis-2026-12-01-round3.md)).
> Dieses Dokument ließ **eine** These offen (§4.3: „die Kette über Isaacs eigene Aufzeichnung
> plus das Replay-Zertifikat"). Runde 3 hat auch diese **letzte These widerlegt**:
> [PoE](https://arxiv.org/html/2607.05397) formalisiert sie (Execution Attestation Certificate),
> [NovaFabric](https://arxiv.org/html/2609.12582) baut sie (Run Capsule, Merkle-Log,
> Evidence Bundle), [AgentReplay](https://github.com/gadda00/agentreplay) liefert sie als
> MIT-Paket, und [CertPro](https://apps.allenimmunology.org/user-documentation/certpro/understand-certificates-of-reproducibility)
> sowie Reconciler verwenden den Begriff „Zertifikat". Damit ist **S1 als Ganzes** (Kette +
> Replay-Zertifikat) ebenfalls Prior Art. Gültig bleibt §1–§3 und die Vorschläge P1–P3 —
> jetzt als Korrektheits- und Audit-Gewinn, **nicht** als Einzigartigkeit.

---

## 0. Suchfelder dieser Runde

| Feld | Warum | Ergebnis |
|------|-------|----------|
| (a) Wirksamkeit eigener Regeln/Skills | Runde-1-Kandidat U1 | **Feld ist besetzt** — 8 Projekte |
| (b) unveränderliche Audit-Trails | U3 | **Feld ist besetzt** — 12 Projekte + Standards |
| (c) epistemische Warrant-Klassen | U2 | **Feld ist besetzt** — 10 Paper, 2 Tools mit `can't tell` |
| (d) Counterfactual-Replay | U4 | **Feld ist besetzt** — 8 Systeme |
| MCP-Kataloge | Runde 1 fehlte | 11 Register, keines signiert Tool-Definitionen |
| Agent-Middleware | Runde 1 fehlte | 10 Frameworks, Checkpointing ist Commodity |
| Coding-Agenten | Runde 1 fehlte | 9 Agenten, Taxonomie-Paper als Quelle |
| HuggingFace | Runde 1 fehlte | 7 Projekte/Datasets |
| Research-Labs | Runde 1 fehlte | METR, Apollo, Redwood, Goodfire |

---

## 1. Befund vorab: zwei Runde-1-Empfehlungen sind gefallen

Das ist der wichtigste Abschnitt dieses Digests.

### U1 („Rule & Skill Efficacy Ledger") ist **kein Neuland**

Runde 1 begründete U1 damit, dass „niemand das für einen personal Kernel macht". Das war
falsch. Es gibt mindestens vier Werkzeuge, die genau das tun — teils deterministisch,
teils gegen die eigene Session-Historie:

| Werkzeug | Was es tatsächlich tut |
|---|---|
| [claude-md-doctor](https://112.cachefly.net/agent-clinic/claude-md-doctor) | „backtest every rule against your own session history to see which rules get **followed, ignored, or never used**", mit Belegzitat |
| [RuleReceipt](https://rulereceipt.dev/) | prüft die beendete Session gegen `CLAUDE.md`/`AGENTS.md`/`.cursor/rules`, markiert je Regel **followed / broken / can't tell**, mit der exakten Zeile als Beweis; läuft lokal |
| [agent-instruction-files (policyprop)](https://github.com/Yerkhat1/agent-instruction-files) | 753 Regeln in 410 Repos, Compliance per **AST**, kein LLM — „line-length rules are ceremony" |
| [Agent Immune System](https://github.com/inbusiness23/agent-immune-system) | auditiert `AGENTS.md`/`SKILL.md` auf Bloat, Widersprüche, Drift; Codex-Hook `check`/`log` |

Dazu [ACE](https://github.com/ace-agent/ace), das pro Kontext-Bullet
`helpful=X harmful=Y`-Zähler führt und deterministisch merged. **U1 in der Form
„Zähler pro eigener Regel/Skill" ist damit Prior Art.**

### U3 (Hash-Chain) war schon in Runde 1 als „nicht einzigartig" markiert — jetzt belegt

[Tracekit](https://arxiv.org/html/2609.35659), [Agent Flight Recorder](https://arxiv.org/html/2609.01931)
(hash-chained + Merkle + On-Chain-Anker), [agent-approval-gate](https://github.com/giladresisi/agent-approval-gate)
(hash-chained JSONL, `verify-chain`, `policyVersion` in jedem Eintrag),
[AgentLens](https://agentkitai.github.io/agentlens/compliance-evals.html),
[compliance-ail](https://github.com/banji-007/compliance-ail) (OPA + ImmuDB, fail-closed).
Dazu die reife Infrastruktur: [Trillian](https://github.com/google/trillian),
[Rekor](https://github.com/sigstore/rekor),
[witness](https://github.com/transparency-dev/witness), [RFC 9943 (SCITT)](https://datatracker.ietf.org/doc/rfc9943).

### U2 (Warrant-Klassen) ist ebenfalls besetzt

[AgentLens](https://agentkitai.github.io/agentlens/compliance-evals.html) kettet Eval-Ergebnisse
in denselben Audit-Trail und labelt `method: "deterministic"` vs. `method: "llm_judge"` — mit
der Begründung „a judgment is never mistaken for a proof". Das ist U2, zwei Jahre vor Isaac.
[RuleReceipt](https://rulereceipt.dev/) hat `can't tell` als dritte Klasse.

### U4 (Counterfactual-Replay) ist ein ganzes Forschungsfeld

[Causal Agent Replay](https://arxiv.org/html/2606.08275v1),
[Trajectory_Causal_Attribution](https://github.com/krishddd/Trajectory_Causal_Attribution)
(zero-dep Python, MIT, `P(fail|kept) − P(fail|ablated)`),
[ReplayRCA](https://arxiv.org/html/2610.41025), [Shepherd](https://arxiv.org/html/2605.10913v2)
(Git-artiger Execution-Trace mit Forks, „Counterfactual Replay Optimization"),
[Chronicle](https://arxiv.org/html/2609.20625) (Cut-Point-Replay), DoVer,
und kommerziell [isplay.dev](https://isplay.dev/docs/tutorials/replay-a-counterfactual).

**Konsequenz:** Isaac ist bei (a)–(d) nicht Vorreiter, sondern **Nachzügler** gegenüber
commodity OSS. Jede „einzigartig"-Aussage muss ab hier auf der *Kombination und dem Zweck*
beruhen, nicht auf den Bausteinen. Siehe Abschnitt 5.

---

## 2. Projekt-Inventar — 95 neue Einträge

95 paarweise verschiedene Einträge (Projekte, Paper, Standards, Kataloge), geprüft gegen die
83 Runde-1-Namen: **kein Eintrag wiederholt Runde 1**, außer Tracekit (in der Zeile
explizit als Duplikat markiert, weil nur die 3-Kanal-Trennung neu ist).

Urteil-Spalte: **holt auf** = Isaac fehlt es und es ist nachrüstbar · **Muster** = Idee
übernehmen, kein Import · **nichts neu** = Isaac-Prinzip bereits gedeckt · **Prior Art** =
belegt, dass Isaacs geplante Fähigkeit schon existiert · **meiden** = Do-NOT.

### 2.1 Lücke (a) — Wirksamkeit eigener Regeln/Skills

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [claude-md-doctor](https://112.cachefly.net/agent-clinic/claude-md-doctor) | Backtest jeder Regel gegen eigene Session-Historie; followed/ignored/never-used mit Beleg | **Prior Art für U1** |
| [RuleReceipt](https://rulereceipt.dev/) | Session gegen Regeldatei prüfen; followed/broken/**can't tell**; lokal, 8 Agenten | **Prior Art + Warrant-Vorbild** |
| [policyprop / agent-instruction-files](https://github.com/Yerkhat1/agent-instruction-files) | 753 Regeln/410 Repos, AST-Compliance, „ceremonial vs. wirksam" | **Prior Art, Methodik** |
| [Agent Immune System](https://github.com/inbusiness23/agent-immune-system) | Audit auf Bloat/Widerspruch/Drift, Fehler als Evidenz statt Auto-Regel | Muster (Entscheidungsausgänge) |
| [maintain-agents-md](https://agskills.dev/sentimony/skills/maintain-agents-md) | `agents_chain_size.py`, `instruction_refs.py`, `attribution.md` | Muster (Kettengröße messen) |
| [agents-md (mblode)](https://github.com/mblode/agent-skills/blob/main/skills/agents-md/SKILL.md) | Dead-Weight-Test: „Would removing this cause a mistake?" | Muster (Ablationsfrage) |
| [agentic-os](https://github.com/KbWen/agentic-os) | 5-Schritt-Governance, „no step counts as done without evidence", `.agentcortex/context/` | Muster |
| [agent-workflow](https://github.com/rore/agent-workflow) | Work Record pro Task + CI-Check gegen Diff, Risikoklassifikation | Muster |
| [ACE](https://github.com/ace-agent/ace) | Bullets mit `helpful/harmful`-Zählern, Curator merged deterministisch | **Prior Art für Zähler** |
| [Dynamic Cheatsheet](https://www.anyshift.io/blog/ace-retrieval-layer) | per-Cheatsheet-Nutzungszähler, adaptiv im Prompt | Prior Art (Vorläufer) |
| [A-MEM](https://proceedings.iclr.cc/paper_files/paper/2026/file/8a94ff6f922d995d7d3f4ebf4143e442-Paper-Conference.pdf) | Memory-Einträge als strukturierte Notizen (in ACE referenziert) | Muster |
| [ALTK-Evolve](https://huggingface.co/blog/ibm-research/altk-evolve-sldd) | Support-Counts pro Guideline, kein Summarizing | Muster („Count them, don't collapse") |
| [agentdescent](https://github.com/Birfy/agentdescent/blob/main/docs/algo-ace.md) | ACE-Curator als Beta-Posterior-Akzeptanz | Muster (statistische statt Zähl-Akzeptanz) |
| [STALE](https://www.anyshift.io/blog/ace-retrieval-layer) | Benchmark: bestes Modell 55,2 % beim Schätzen von Memory-Alter | Muster (Staleness messbar) |
| [Before the First Edit?](https://arxiv.org/html/2610.35992v1) | Misst, *wann* Guidance vor der ersten Edit ankommt, Hash vor/nach jeder Aktion | Muster (Hash als Beweis) |

### 2.2 Lücke (b) — Tamper-evident / Audit

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Tracekit](https://arxiv.org/html/2609.35659) | 3 Kanäle (intent/self-report/actions), hash-chained, extern ankerbar, ~24 ms/Event | **Prior Art — Duplikat Runde 1**; neu: 3-Kanal-Trennung als Schema-Vorbild |
| [Agent Flight Recorder](https://arxiv.org/html/2609.01931) | hash-chained + Merkle-Batching + On-Chain-Anker, Trust-Modell für 5 Ankerarten | **Prior Art** |
| [agent-approval-gate](https://github.com/giladresisi/agent-approval-gate) | JSONL-Hashkette, `verify-chain`, `policyVersion` je Eintrag, Tamper-Fixture im Test | **Prior Art, nächstes Vorbild** |
| [AgentLens](https://agentkitai.github.io/agentlens/compliance-evals.html) | Eval-Ergebnis in denselben Trail gekettet, `method` deterministic vs. llm_judge | **Prior Art für U2** |
| [compliance-ail](https://github.com/banji-007/compliance-ail) | OPA + ImmuDB + SPIFFE, fail-closed, „honest about its limits" | Prior Art (Governance-Gate) |
| [agenticgovernance.digital](https://agenticgovernance.digital/how-to-build-it) | 6 Teile: Events, Seal Chain, Attestation, Mandate, Inventory, **Seed** (Zufalls-Audit) | Muster (**Seed** fehlt Isaac) |
| [cordum.io audit trail](https://cordum.io/blog/ai-agent-audit-trail) | Entscheidung statt Aktion protokollieren: matched rule, policy version, approval | Muster |
| [Cygnux Labs](https://cygnuxlabs.com/research/agent-records-that-cannot-be-rewritten) | 3-Kanal-Ledger, 24 ms, korrekt bei 16 parallelen Schreibern | Prior Art |
| [Trillian](https://github.com/google/trillian) | Merkle-Log, Inclusion/Consistency-Proofs | Standard-Infra |
| [Rekor](https://github.com/sigstore/rekor) | Transparency Log, signed tree head, Inclusion-Proof | Standard-Infra |
| [witness](https://github.com/transparency-dev/witness) | Counter-Signing von Checkpoints gegen Split-View | Muster (Anker-Vertrauen) |
| [RFC 9943 / SCITT](https://datatracker.ietf.org/doc/rfc9943) | Signed Statements + Receipt = Registrierungsbeweis | Standard |
| [ImmuDB](https://github.com/banji-007/compliance-ail) | unveränderbare DB als Ledger-Backend | meiden (neue Dependency) |

### 2.3 Lücke (c) — Warrant, Kalibrierung, Abstention

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Semantic Entropy](https://aclanthology.org/2025.acl-long.1429.pdf) | Unsicherheit über Bedeutungscluster statt Token | Muster |
| [ACSE](https://ijcai.org/proceedings/2026/711) | Conformal-kalibrierte Semantik-Entropie, finite-sample Guarantee | Muster (mathematisch belegt) |
| [I-CALM](https://arxiv.org/html/2604.03904v2) | Confidence-bewusste Abstention, Ablation zeigt Over-/Under-Abstention | Muster |
| [Geometry-Calibrated Conformal Abstention](https://arxiv.org/html/2604.27914) | Abstention via Repräsentationsgeometrie, 75 % Conditional Correctness | Muster |
| [Pause and Reflect](https://arxiv.org/html/2605.14098) | Conformal Risk Control auf CoT-Aggregation, confident-error gebunden | Muster |
| [DINCO](https://proceedings.iclr.cc/paper_files/paper/2026/file/c50bf8e50041545841e28c0b052f76d0-Paper-Conference.pdf) | Verbalisierte Konfidenz gegen selbst-generierte Distraktoren normalisiert | Muster |
| [Uncertainty in the Wild](https://aclanthology.org/2025.acl-long.1429.pdf) | Nur MARS/Semantic Entropy/Eccentricity robust unter Distribution-Shift | **Warnung: Calibration driftet** |
| [Question-level probing](https://aclanthology.org/2026.emnlp-main.2109.pdf) | Prompt-Level-Unsicherheit ist zu konservativ; Reformatierung proben | Muster |
| [CAP](https://royalsocietypublishing.org/rsta/article/384/2327/20260061/483104/Uncertainty-aware-large-language-models-a-scoping) | gelernte, instanz-konditionale Abstention-Policy | Muster |
| [MHLP](https://proceedings.iclr.cc/paper_files/paper/2026/file/d842425e4bf79ba039352da0f658a906-Paper-Conference.pdf) | Prompt-Unsicherheit, Abstention-ROC 77,9 % | Muster |

### 2.4 Lücke (d) — Counterfactual-Replay

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Trajectory_Causal_Attribution](https://github.com/krishddd/Trajectory_Causal_Attribution) | checkpointed deterministischer Replay, Step-Ablation, Point-of-Commitment, Shapley; zero-dep | **Prior Art, direkt nutzbar als Vorbild** |
| [ReplayRCA](https://arxiv.org/html/2610.41025) | Single-Replacement-Action + Placebo, „the replay is the ground truth" | Prior Art |
| [Shepherd](https://arxiv.org/html/2605.10913v2) | Execution-Trace als Git (commit/branch/checkout), Counterfactual Replay Optimization | **Prior Art, stärkste Analogie zu Isaacs Trace** |
| [Chronicle](https://arxiv.org/html/2609.20625) | Cut-Point-Replay: Teil der Grenzen live, Rest aus Aufzeichnung | Muster (billiger als Voll-Replay) |
| [GCJR](https://arxiv.org/html/2608.29228) | minimale Reparatur-Familien, 52–55 % weniger Replay-Calls | Muster |
| [DoVer](https://proceedings.iclr.cc/paper_files/paper/2026/file/2f5fdce256ff0d7fb774da76e5e63209-Paper-Conference.pdf) | Checkpointing-Layer für AG2, Intervention per Message-Edit, Resume | Prior Art |
| [isplay.dev](https://isplay.dev/docs/tutorials/replay-a-counterfactual) | kommerziell: Checkpoint → Branch → Intervention → Replay | Prior Art (Produkt) |
| [Attributing Agent Failures…](https://arxiv.org/html/2611.05650v1) | fordert **Replay-Zertifikat**; keines der Systeme liefert es | **Lücke: Zertifikat** |

### 2.5 MCP-Kataloge (Runde 1 fehlte)

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Official MCP Registry](https://modelcontextprotocol.io/registry) | `server.json`, Namespace per DNS/GitHub verifiziert, **nur Metadaten** | Muster (Namespace ≠ Sicherheit) |
| [Glama](https://fastero.com/blog/mcp-registry) | größter Index, License/Quality/Maintenance-Grades | Muster |
| [Docker MCP Catalog](https://docs.docker.com/ai/mcp-catalog-and-toolkit/catalog) | Container, **von Docker gebaut und signiert**, SBOM | **Muster: Signatur schlägt Listing** |
| [GitHub MCP Registry](https://fastero.com/blog/mcp-registry) | kuratierte Auswahl aus dem offiziellen Register | nichts neu für Isaac |
| [PulseMCP](https://fastero.com/blog/mcp-registry) | official/community-Label, pausiert | nichts neu |
| [mcp.so](https://fastero.com/blog/mcp-registry) | Community-Verzeichnis mit Setup-Guides | nichts neu |
| [awesome-mcp-servers](https://ai-search-tools.com/guides/mcp-server-registries-and-directories-where-to-list-yours-so-coding-agents-find-it-in-2026) | PR-reviewte Liste | nichts neu |
| [Claude Connectors Directory](https://fastero.com/blog/mcp-registry) | „Verified: tools tested, **not a security audit**" | Muster (ehrliche Label) |
| [Smithery](https://paywithlocus.com/guides/mcp-server-directories) | Hosting/CLI/Accounts am 31.10.2026 eingestellt | **Warnung: Katalog-Risiko** |
| [MCP Market](https://fastero.com/blog/mcp-registry) | „Official"-Badge käuflich | meiden |
| [API Tracker MCP](https://www.apideck.com/blog/mcp-server-directories) | 165.562 Ergebnisse, Quellen-Zeitstempel | Muster (Herkunft datiert) |

### 2.6 Agent-Middleware (Runde 1 fehlte)

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [LangGraph](https://docs.langchain.com/oss/python/langgraph/checkpointers) | Checkpointer je Super-Step, Threads, Time-Travel, HITL-Interrupts | nichts neu (Isaac hat eigene Pipeline) |
| [LlamaIndex Workflows](https://vdf.ai/blog/best-ai-agent-frameworks/) | event-getrieben, Context-Serialisierung, at-least-once | nichts neu |
| [Pydantic-AI / pydantic-graph](https://pydantic.dev/articles/best-python-ai-agent-frameworks) | typisierte Deps/Outputs, OTel; **kann nach Mid-Node-Crash nicht resumen** | Muster (Typisierung) |
| [CrewAI](https://vdf.ai/blog/best-ai-agent-frameworks/) | Crews + Flows; laut Konformanztest **re-executed abgeschlossene Effekte** | **Warnung** |
| [Microsoft Agent Framework](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0) | Nachfolger von AutoGen+Semantic Kernel, YAML-Agenten, Checkpoints | nichts neu |
| [Semantic Kernel](https://pydantic.dev/articles/best-python-ai-agent-frameworks) | Plugin-/Memory-Architektur, in MAF aufgegangen | nichts neu |
| [Strands Agents](https://vdf.ai/blog/best-ai-agent-frameworks/) | Session-Manager, Interrupts, OTel | nichts neu |
| [Mastra](https://vdf.ai/blog/best-ai-agent-frameworks/) | TS, suspend/resume, Autoring von MCP-Servern | nichts neu |
| [Deep Agents](https://pydantic.dev/articles/best-python-ai-agent-frameworks) | Planung/Subagenten/Filesystem-Kontext | meiden (zweiter Orchestrator) |
| [Resume Means Resume](https://arxiv.org/html/2608.03836v3) | TLA+-Contract; findet echte Resume-Bugs in 5 Frameworks | **Muster: Konformanz statt Vertrauen** |

### 2.7 Coding-Agenten (Runde 1 fehlte)

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [Inside the Scaffold](https://arxiv.org/html/2604.03515v2) | Source-Code-Taxonomie: Cline = granulärste Approvals, Aider = Mensch als Grenze, OpenHands = FastAPI-Action-Server | **Muster: Vergleichsachsen** |
| [OpenHands SDK](https://arxiv.org/html/2511.03690v2) | `SecurityAnalyzer` (low/medium/high/unknown) + `ConfirmationPolicy` | **Muster: Risikoklasse statt Ja/Nein** |
| [OpenHands Hooks](https://docs.openhands.dev/openhands/usage/customization/hooks) | Lifecycle-Hooks, Exit 2 = Block, JSON `decision/reason/additionalContext` | Muster |
| [SWE-agent](https://arxiv.org/html/2604.03515v2) | Container als Sicherheitsgrenze, ACI-Interface | nichts neu |
| [Cline](https://github.com/cline/cline) | per-Tool/per-Scope-Approvals, `CommandPermissionController`, Checkpoints/Revert | Muster (Revert pro Edit) |
| [OpenCode](https://arxiv.org/html/2604.03515v2) | Policy-Permission, Allow Once/Always/Reject, **kein** OS-Sandbox | Muster |
| [mini-SWE-agent](https://arxiv.org/html/2604.03515v2) | stateless Subshels, ~100 Zeilen | nichts neu |
| [Open SWE](https://github.com/langchain-ai/open-swe) | deterministische Thread-ID, Middleware als Safety-Net, Approval nur für Pushes | Muster |
| [CodeTracer / CodeTraceBench](https://huggingface.co/datasets/NJU-LINK/CodeTraceBench) | 4.316 Trajektorien mit Step-Labels „incorrect/unuseful" | **Muster: Step-Labels für Efficacy** |

### 2.8 HuggingFace & Ökosystem

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [smolagents](https://github.com/huggingface/smolagents) | ~1.000 Zeilen, `CodeAgent` schreibt Aktionen als Python | Muster (Größe als Tugend) |
| [lighteval](https://github.com/huggingface/lighteval) | 1000+ Tasks, sample-by-sample Ergebnisse zum Debuggen | Muster (Einzelprobe statt Aggregat) |
| [distilabel](https://huggingface.co/docs/hub/en/datasets-distilabel) | synthetische Daten + AI-Feedback als Pipeline | nichts neu |
| [Open-SWE-Traces](https://huggingface.co/datasets/nvidia/Open-SWE-Traces) | 489k Agent-Trajektorien, „cleaned up trajectories exhibiting git hacking" | Muster (Datenhygiene) |
| [SMOLTRACE](https://huggingface.co/blog/kshitijthakkar/tracemind-ecosystem) | Eval schreibt 4 versionierte Datasets statt stdout | Muster (Eval als Daten) |
| [TraceMind](https://huggingface.co/blog/kshitijthakkar/tracemind-ecosystem) | MCP-Server als HF Space für Traces | nichts neu |
| [Arize Phoenix + OpenInference](https://huggingface.co/blog/smolagents-phoenix) | Auto-Instrumentation von smolagents per OTel | nichts neu |
| [Langfuse](https://langfuse.com/blog/2025-03-19-ai-agent-comparison) | Tracing/Eval, Framework-Vergleich | nichts neu |
| [Opik](https://github.com/comet-ml/opik) | Debug/Eval/Monitor für Agenten | nichts neu |
| [MLflow](https://github.com/mlflow/mlflow) | Agent-/LLM-Platform inkl. Tracing | nichts neu |

### 2.9 Research-Labs

| Projekt | Was es tatsächlich tut | Urteil |
|---|---|---|
| [METR](https://metr.org/blog/2026-11-20-q4-2026-capability-update/) | Time-Horizon-Benchmark: Verdopplung ~3,6 Monate; „getting harder to measure" | Muster (Ehrlichkeit über Messgrenzen) |
| [Apollo Research](https://www.apolloresearch.ai/blog/towards-embedded-evaluations-for-ai-monitoring) | **claim-basierte** Evals: 4–5 falsifizierbare Claims statt Scores | **Muster: Claim statt Score** |
| [Redwood Research](https://www.redwoodresearch.org/blog/simulated-control-evaluations) | Safety = P(Detektion vor undetektierter Aktion), Audit-Budget-Kurven | Muster (Metrik-Design) |
| [Goodfire](https://openai.com/index/our-first-phase-of-embedded-assessments) | eingebettete Interpretability-Reviews | nichts neu für Isaac |
| [OpenAI embedded assessments](https://openai.com/index/our-first-phase-of-embedded-assessments) | externe Assessoren prüfen Claims im Entwicklerhaus | Muster (externe Prüfung) |

### 2.10 Standards

| Standard | Was er festlegt | Urteil |
|---|---|---|
| [W3C PROV-DM](https://www.w3.org/TR/prov-dm) | `entity`/`activity`/`agent`, `used`/`generated`/`wasDerivedFrom`, Bundles | **Muster: Isaacs Trace sollte PROV-kompatibel benennen** |
| [OpenLineage](https://openlineage.io/docs/spec/object-model) | Job/Run/Dataset + Facets, START→COMPLETE/FAIL | Muster (Facets = Erweiterbarkeit) |
| [From Agent Traces to Trust](https://arxiv.org/html/2606.04990v2) | Survey: „a unified schema is still needed" | **Rechtfertigt Isaacs Schema-Arbeit** |

*Bewusst nicht erneut gelistet (Runde-1-Duplikate): OTel GenAI-Semconv, Tracekit, PROV-AGENT,
Causal Agent Replay, partage.ai — dort bereits analysiert.*

---

## 3. Drei Integrationsvorschläge (Details: `docs/INTEGRATION_PROPOSALS_2026-11-30.md`)

Alle drei **implementieren bestehende unveränderliche Verfassungsprinzipien** statt neue
Fähigkeiten zu erfinden: `track_learning_provenance`, `audit_relevant_actions`,
`truth_over_pleasing`. Das ist der Grund, warum sie trotz „consolidate core" vertretbar sind.

### P1 — `skills.Skill` + `procedure_memory` → Efficacy-Ledger mit drei Wahrheitswerten

**Modul:** `skills.py` (neuer Record-Typ, `Skill` bleibt frozen), Zähler in
`data/skill_efficacy.json` (Muster von `memory_usage.py`), Hook neben
`format_retrieval_context()`.

```python
EfficacyVerdict = Literal["followed", "violated", "unknown"]

@dataclass(frozen=True)
class SkillEfficacy:
    name: str
    helpful: int = 0        # ACE-kompatibel benannt
    harmful: int = 0
    unknown: int = 0        # RuleReceipt: "can't tell" darf nie zu "helpful" werden
    last_evidence: str = ""  # exakte Zeile/Datei, keine Prosa
    last_trace_id: str = ""

def record_skill_outcome(name: str, verdict: EfficacyVerdict, evidence: str, trace_id: str) -> SkillEfficacy: ...
def skill_efficacy(name: str) -> SkillEfficacy | None: ...
```

**Beweis-Test:** `test_skill_efficacy_unknown_is_not_helpful` — ein Skill ohne prüfbare
Regel erzeugt `unknown+=1` und **niemals** `helpful`; `test_skill_efficacy_survives_reload`.

### P2 — `decision_trace.TraceEntry` += `warrant`, `audit.py` += Hash-Kette

**Modul:** `decision_trace.py` (additive Felder, `TracePhase` unverändert), `audit.py`.

```python
class Warrant(Enum):
    OBSERVED = "observed"   # Kernel hat es selbst gesehen (Tool-Ausgabe, Datei-Diff)
    REPORTED = "reported"   # Modell behauptet es (Self-Report)
    INFERRED = "inferred"   # abgeleitet, nicht ausgeführt  ← Default
    DISPUTED = "disputed"
    UNKNOWN  = "unknown"

@dataclass(frozen=True)
class TraceEntry:
    ...                                   # bestehende Felder unverändert
    warrant: Warrant = Warrant.INFERRED   # Default = nicht als Fakt behandelbar
    prev_hash: str = ""
    entry_hash: str = ""
    policy_version: str = ""              # agent-approval-gate-Muster

def verify_chain(path: Path) -> ChainStatus: ...   # ok | broken_at(seq) | truncated_needs_anchor
def anchor_head(path: Path, out: Path) -> str: ...  # sha256(head) → data/audit_anchor.json
```

**Beweis-Tests:** `test_trace_entry_defaults_to_inferred` (Regel 3 der Engineering-Regeln
wird mechanisch), `test_chain_detects_mutation_and_truncation` (ein Feld ändern → `broken_at`;
letzte N Zeilen löschen → `truncated_needs_anchor`, nicht `ok`).

### P3 — `evals/replay_eval.py` → Ablation mit **Replay-Zertifikat**

**Modul:** `evals/replay_eval.py` (existiert als A–G-Routing-Replay, wird erweitert).

```python
@dataclass(frozen=True)
class ReplayCertificate:
    restored_state_digest: str
    observations_reproduced: bool   # byte-genau, sonst keine Kausal-Aussage
    steps_replayed: int

@dataclass(frozen=True)
class AblationResult:
    effect: Literal["changed_route", "changed_output", "no_effect"]
    certificate: ReplayCertificate

def ablate(trace_id: str, *, drop_memory_id: str | None = None, drop_skill: str | None = None) -> AblationResult: ...
```

**Beweis-Test:** `test_ablation_without_certificate_is_inferred` — wenn
`observations_reproduced is False`, darf `effect` **nicht** als kausal in den
Efficacy-Ledger geschrieben werden (Warrant bleibt `INFERRED`). Genau dieses Zertifikat
fordert [arXiv 2611.05650](https://arxiv.org/html/2611.05650v1) und **keines** der acht
Replay-Systeme liefert es.

---

## 4. Prior-Art-Nachweis für die Kombination

### 4.1 Die Kombination, präzise formuliert

> **S1:** Ein lokaler, verfassungsgebundener Single-Owner-Kernel, der (1) jede eigene
> Regel/Skill und jede genutzte Erinnerung mit einem (2) **replay-verifizierten**
> Wirksamkeitswert versieht, (3) diesen Beleg in einem hash-verketteten, ankerbaren
> Audit-Trail führt, (4) jedem Eintrag eine epistemische Warrant-Klasse gibt und (5) das
> Ganze unter einer unveränderlichen Verfassung mit Consent-Gate stellt — und dem Owner die
> Frage „welche meiner Regeln und Erinnerungen verdienen ihren Platz?" beantwortet.

### 4.2 Fünf gezielte Suchen

| Suche | Was sie förderte | Ergebnis für S1 |
|---|---|---|
| „helpful/harmful counter + constitution + hash chain" | ACE (Zähler), Tracekit (Chain), partage (Constitution) — **nie dasselbe System** | Bausteine getrennt ✔ |
| „measure which of my AGENTS.md rules help" | claude-md-doctor, RuleReceipt, policyprop, Agent Immune System | **(1) existiert mehrfach** ✘ |
| „personal AI kernel constitution per-rule efficacy replay verified" | keine Treffer mit allen Begriffen; ConMem/REFLECT nur forschungsseitig | **(1)+(5) nicht gefunden** ✔ |
| Warrant-Klassen in Audit-Trails | AgentLens (`deterministic` vs `llm_judge`), RuleReceipt (`can't tell`), Seam | **(4) existiert** ✘ |
| Replay-verifizierte Attribution | Causal Agent Replay, TCA, ReplayRCA, Shepherd, isplay | **(2) existiert, ohne Zertifikat** ~ — **in Runde 3 mit Zertifikat gefunden** (PoE, NovaFabric) |

### 4.3 Urteil

**S1 existiert als Ganzes nicht — aber nicht aus Stärke, sondern aus Zufall der
Zusammenstellung. Vier der fünf Bestandteile sind commodity.**

- **(1) Regel-Effizienz:** existiert (claude-md-doctor, RuleReceipt, policyprop).
- **(2) Replay-Attribution:** existiert (TCA, ReplayRCA, Shepherd) — **ohne** Zertifikat.
- **(3) Hash-Chain + Anker:** existiert (Tracekit, Flight Recorder, approval-gate).
- **(4) Warrant-Klassen:** existiert (AgentLens, RuleReceipt, Seam, Decision-Point-Ledgers).
- **(5) Verfassung + Consent-Gate:** existiert (partage.ai, compliance-ail).
- **(1)∧(4) für *eigene* Regeln *und* Erinnerungen in *einem* lokalen Kernel: nicht gefunden.**
- **(2) mit Replay-Zertifikat: am 2026-11-30 nicht gefunden — ⚠️ durch Runde 3 widerlegt**
  (PoE, NovaFabric, AgentReplay). Die Lücke, die
  [arXiv 2611.05650](https://arxiv.org/html/2611.05650v1) als offenen Standard benennt, ist
  als Fähigkeit inzwischen besetzt. Siehe
  [`Runde 3 §3`](deep-analysis-2026-12-01-round3.md).

**Der schärfste Beleg kommt von RuleReceipt selbst** (verifiziert am 2026-11-30 durch
Abruf der Seite): Das Werkzeug hat die Warrant-Klassen bereits — `followed` / `broken` /
„couldn't tell" — und trennt Opinion von Verdict: *„An AI opinion (with `--llm`) is labelled
as an opinion and never counted as a verdict. When the evidence doesn't settle it, the answer
is 'couldn't tell,' never a guess."* Und es räumt die verbleibende Lücke selbst ein:
*„The transcript is a file on your own machine — anyone with access to it could edit it …
The hash proves the report matches the file it read; it does not prove that file is an
unmodified record of the session."*

Damit ist präzise bestimmt, was **nicht** mehr zu holen ist (Regel-Zähler, Warrant-Klassen,
Compliance-Report) und was offen bleibt: die **Kette über Isaacs eigene Aufzeichnung**
plus das **Replay-Zertifikat**. Genau diese Naht nennt RuleReceipt als seine Grenze.

> **Korrektur (Runde 3):** Diese Naht war am 2026-11-30 offen — sie ist es **nicht mehr**.
> Runde 3 fand sie an drei Stellen geschlossen: PoE (EAC nur bei `PoE=1` und erfolgreichem
> Replay), NovaFabric (Capsule + Replay + Evidence Bundle) und AgentReplay (MIT, bit-exakt).
> Die folgende Aussage „nicht gefunden" war der Stand dieser Runde und ist überholt.

**Klartext:** „Isaac kann messen, welche seiner Regeln wirken" ist **nicht** einzigartig —
das können vier OSS-Werkzeuge, zwei davon deterministisch und lokal. Einzigartig ist
bestenfalls die **Klammer**: die Verfassung entscheidet, was als Wirksamkeitsbeleg gilt,
und der Audit-Trail, der beweist, was Isaac getan hat, ist derselbe, der beweist, was seine
Regeln wert sind. Das ist eine **Positionierungs-These, kein Burggraben** — ein fähiges Team
setzt ACE-Zähler + Tracekit-Kette + TCA-Replay in Wochen zusammen.

### 4.4 Was daraus für die Mission folgt

Die Mission „Funktionen, die es so auf dem Markt nicht gibt" ist auf Feature-Ebene **nicht
mehr erfüllbar** in diesem Feld; die letzten 12 Monate haben genau die Features geliefert,
die Isaac vorhatte. Realistisch bleibt:

1. **Aufholen** bei (a) und (b) — sonst ist Isaac schlechter auditierbar als ein
   Claude-Code-Skill aus einem 38-Sterne-Repo.
2. ~~**Eine** schmale Lücke besetzen, die das Feld selbst als offen benennt: das
   **Replay-Zertifikat**~~ — ⚠️ **durch Runde 3 widerlegt** (PoE, NovaFabric, AgentReplay).
   Der Bau bleibt sinnvoll, aber als **Korrektheitsgewinn**: das Zertifikat als Bedingung
   dafür, dass eine Kausalaussage als `OBSERVED` statt `INFERRED` im Audit landen darf
   (P3 + P2 zusammen).
3. Nicht mehr „einzigartige Skills" anstreben, sondern **eine überprüfbare Aussage**, die
   sonst niemand machen kann: *„Isaac kann für jede seiner Regeln und Erinnerungen
   vorweisen, ob sie je etwas verändert haben — und zwar in einem Trail, den er nicht
   nachträglich umschreiben kann."*

---

## 5. Verifikation & Grenzen

**Geprüft:** Jede Projektzeile stammt aus einem in dieser Runde tatsächlich abgerufenen
Suchergebnis; URLs wurden unverändert übernommen. Die Neuheit gegenüber Runde 1 wurde per
Extraktion der 83 Runde-1-Namen geprüft (Abschnitt 2 enthält keine davon; OTel,
Tracekit, PROV-AGENT, Causal Agent Replay und partage.ai sind explizit als Duplikate
markiert und nur mit neuem Erkenntnisgewinn zitiert).

**Nicht geprüft:** Star-Zahlen/Betriebsdauer der kleinen Projekte (nur wo ein Vorschlag
davon abhängt: claude-md-doctor = MIT/38 Sterne, RuleReceipt = lokal, TCA = MIT);
Lizenzen von Trillian/Rekor (nicht übernommen, nur als Referenzdesign);
Laufzeitverhalten von Isaacs Modulen (nur gelesen, nichts ausgeführt).

**Geändert:** zwei Research-/Design-Dateien + eine Zeile im Digests-README. Kein Code,
keine Verfassung, kein Commit.
