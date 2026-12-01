# Integrationsvorschläge 2026-11-30 (Runde 2) — Design, keine Implementierung

**Status:** Design-Artefakt. Kein Code, keine Verfassungsänderung, kein Commit.
**Grundlage:** [`research_digests/deep-analysis-2026-11-30-round2.md`](../research_digests/deep-analysis-2026-11-30-round2.md)
**Kategorie:** P1 = C (Observability) · P2 = C · P3 = E (Eval) mit Wirkung auf A

Alle drei Vorschläge setzen **bestehende unveränderliche Verfassungsprinzipien** um:

| Prinzip (`constitution.py`) | Bisher | Mit P1/P2/P3 |
|---|---|---|
| `track_learning_provenance` | deklarativ | jeder Lern-Beitrag hat Evidenz + Zähler |
| `audit_relevant_actions` | Log, veränderbar | Hash-Kette, Verifikation, Anker |
| `truth_over_pleasing` | deklarativ | `warrant=OBSERVED` nur mit Replay-Zertifikat |

Damit ist es keine Feature-Erweiterung gegen „consolidate core", sondern das Einlösen
bereits beschlossener Prinzipien. Alle drei sind additiv und fail-soft.

---

## Prior Art — vor dem Bauen lesen

| Vorschlag | Nächstes bestehendes System | Was P weglässt / anders macht |
|---|---|---|
| P1 | [ACE](https://github.com/ace-agent/ace) (`helpful/harmful`), [RuleReceipt](https://rulereceipt.dev/) (`can't tell`), [claude-md-doctor](https://112.cachefly.net/agent-clinic/claude-md-doctor) | keine Playbook-Evolution, kein LLM-Curator; nur Zähler + Evidenzzeile |
| P2 | [agent-approval-gate](https://github.com/giladresisi/agent-approval-gate) (Hashkette, `policyVersion`), [Tracekit](https://arxiv.org/html/2609.35659), [AgentLens](https://agentkitai.github.io/agentlens/compliance-evals.html) (`method`-Label) | stdlib-only, kein Server, keine zweite Trace-Welt |
| P3 | [Trajectory_Causal_Attribution](https://github.com/krishddd/Trajectory_Causal_Attribution), [ReplayRCA](https://arxiv.org/html/2610.41025), [Shepherd](https://arxiv.org/html/2605.10913v2) | **Replay-Zertifikat** als Pflicht — von keinem der Systeme geliefert, in [arXiv 2611.05650](https://arxiv.org/html/2611.05650v1) als offener Standard benannt |

---

## P1 — Efficacy-Ledger für Skills und Prozeduren

### Warum

`tool_registry.ToolEntry` hat `trust`, `success_count`, `failure_count`, `last_status`.
`skills.Skill` hat `name`, `description`, `body`, `version`. Isaac misst seine Werkzeuge und
nicht seine Regeln — genau die Lücke, die [Guardrails Beat Guidance](https://arxiv.org/html/2604.11088)
quantifiziert (11 von 18 Regeln inert, 4 schädlich).

### Datenfeld / Interface

```python
# skills.py — Ergänzung, Skill bleibt unverändert (frozen, dateibasiert)
from typing import Literal

EfficacyVerdict = Literal["followed", "violated", "unknown"]

@dataclass(frozen=True)
class SkillEfficacy:
    name: str
    helpful: int = 0          # ACE-kompatibel benannt, damit vergleichbar
    harmful: int = 0
    unknown: int = 0          # "can't tell" — darf NIE als helpful zählen
    last_evidence: str = ""   # exakte Zeile/Datei/AST-Knoten, niemals Prosa
    last_trace_id: str = ""
    updated_at: str = ""

def record_skill_outcome(
    name: str,
    verdict: EfficacyVerdict,
    *,
    evidence: str,
    trace_id: str = "",
) -> SkillEfficacy | None:
    """Fail-soft: unbekannter Skill → None, kein Crash, kein Log von Inhalten."""

def skill_efficacy(name: str) -> SkillEfficacy | None: ...
def efficacy_report() -> list[SkillEfficacy]:
    """Sortiert nach harmful desc; für `status:skills` und Digest."""
```

Persistenz: `data/skill_efficacy.json`, Schreibmuster wie `memory_usage.py`
(JSONL/Zähler, keine Inhalte, gehashte Query). Kein zweiter Speicherpfad für Fakten.

Klassifikation nach ACE-Vorbild, aber ohne LLM:
`harmful / (helpful + harmful) > 0.5` **und** `trials >= 5` → `distorting`;
`trials >= 5` und `helpful == 0` → `inert`; sonst `shaping`.

### Beweis-Tests

```python
def test_skill_efficacy_unknown_is_not_helpful():
    """Eine Regel ohne prüfbare Bedingung erzeugt unknown+=1, nie helpful."""
    record_skill_outcome("research-watch", "unknown", evidence="no checkable clause")
    eff = skill_efficacy("research-watch")
    assert (eff.unknown, eff.helpful) == (1, 0)

def test_skill_efficacy_survives_reload(): ...
def test_efficacy_report_marks_inert_after_threshold(): ...
def test_record_unknown_skill_is_fail_soft(): ...   # gibt None, wirft nicht
```

**Do-NOT:** keine automatische Deaktivierung von Skills aus Zählern, kein Prompt-Umbau,
keine Inhalte im Ledger.

---

## P2 — Warrant-Klasse + Hash-Kette in Trace und Audit

### Warum

`audit.py` und `decision_trace.py` enthalten kein `hashlib`, kein `sha256`, kein
`prev_hash`. Der Trail ist damit ein Selbstbericht
([From Agent Traces to Trust](https://arxiv.org/html/2606.04990v2): Trace-Assurance ist
„the least developed attribute"). `TraceEntry` hat außerdem kein Feld, das
„beobachtet" von „behauptet" trennt — obwohl
[Decision-Point Ledgers](https://pys8vc40ox3z7qxp.public.blob.vercel-storage.com/files/0b404829eb9403f4-8f9f81dc-4b1b-4d80-99e5-841ef042b557-Decision-Point_Ledgers_Apart_Sprint.pdf)
`Epistemics` als Pflichtfeld führen.

### Datenfeld / Interface

```python
# decision_trace.py — additiv; TracePhase bleibt unverändert (12 Phasen)
class Warrant(Enum):
    OBSERVED = "observed"   # Kernel hat es selbst gesehen: Tool-Ausgabe, Datei-Diff, Exit-Code
    REPORTED = "reported"   # Modell behauptet es (Self-Report)
    INFERRED = "inferred"   # abgeleitet, nicht ausgeführt   ← Default
    DISPUTED = "disputed"   # Quellen widersprechen sich
    UNKNOWN  = "unknown"    # keine Grundlage

@dataclass(frozen=True)
class TraceEntry:
    sequence: int
    ts: float
    phase: TracePhase
    event: str
    data: dict[str, Any] = field(default_factory=dict)
    event_id: str = ""
    # neu, additiv:
    warrant: Warrant = Warrant.INFERRED
    policy_version: str = ""
    prev_hash: str = ""
    entry_hash: str = ""

def canonical_json(entry: TraceEntry) -> bytes: ...   # sort_keys, keine Floats-Drift
def verify_chain(path: Path) -> ChainStatus: ...
def anchor_head(path: Path, out: Path) -> str: ...     # sha256(head) → data/audit_anchor.json
```

```python
# audit.py
@dataclass(frozen=True)
class ChainStatus:
    ok: bool
    reason: Literal["ok", "broken_at", "truncated_needs_anchor", "unreadable"] = "ok"
    sequence: int | None = None
```

`entry_hash = sha256(prev_hash || canonical_json(entry_ohne_hash))`.
`truncated_needs_anchor` ist **kein** `ok`: eine gekürzte Kette ist ohne externen Anker
nicht unterscheidbar von einer legitimen Kürzung — dieselbe Grenze, die Tracekit selbst
einräumt („tail truncation… invisible to the chain alone").

### Beweis-Tests

```python
def test_trace_entry_defaults_to_inferred():
    """Regel 3 (keine inferierte Kausalität als Fakt) wird mechanisch."""
    assert DecisionTrace().add(TracePhase.RETRIEVAL, "x").warrant is Warrant.INFERRED

def test_chain_detects_mutation(tmp_path):
    """Ein geändertes Feld ⇒ broken_at, nicht ok."""
def test_chain_detects_truncation(tmp_path):
    """Letzte Zeilen entfernt ⇒ truncated_needs_anchor."""
def test_chain_survives_process_restart(tmp_path):
    """Kette startet vom letzten Hash, nicht neu bei Genesis."""
def test_anchor_head_is_stable():
    """Gleicher Trail ⇒ gleicher Anker-Hash (deterministisch)."""
```

**Do-NOT:** kein zweites Trace-Typensystem (siehe `docs/DRIVE_PATCH_REVIEW_2026-07-24.md`),
kein OTel-Doppeltyp, keine Krypto-Dependency außer `hashlib`.

---

## P3 — Ablation mit Replay-Zertifikat

### Warum

`evals/replay_eval.py` prüft A–G-Routing deterministisch, aber ohne Counterfactual.
Acht Systeme machen Counterfactual-Replay (TCA, ReplayRCA, Shepherd, Chronicle, GCJR, DoVer,
Causal Agent Replay, isplay), **keines** berichtet ein gemessenes Zertifikat — genau die
Lücke, die [arXiv 2611.05650](https://arxiv.org/html/2611.05650v1) als Reporting-Standard
fordert.

### Datenfeld / Interface

```python
# evals/replay_eval.py — Erweiterung des bestehenden Harness
@dataclass(frozen=True)
class ReplayCertificate:
    restored_state_digest: str     # sha256 des rekonstruierten Zustands
    observations_reproduced: bool  # byte-genau? sonst keine Kausal-Aussage
    steps_replayed: int
    base_trace_id: str

@dataclass(frozen=True)
class AblationResult:
    effect: Literal["changed_route", "changed_output", "no_effect"]
    certificate: ReplayCertificate | None
    warrant: Warrant                # OBSERVED nur mit Zertifikat, sonst INFERRED

def ablate(
    trace_id: str,
    *,
    drop_memory_id: str | None = None,
    drop_skill: str | None = None,
) -> AblationResult: ...
```

Regel: `warrant = OBSERVED` **nur wenn** `certificate.observations_reproduced` und
`restored_state_digest` dem Baseline-Digest entspricht. Sonst `INFERRED` — und `INFERRED`
darf nach P1 **nicht** als `helpful` in den Efficacy-Ledger.

### Beweis-Tests

```python
def test_replay_reproduces_baseline_before_ablation():
    """Ohne Ablation identische Route UND certificate.observations_reproduced."""

def test_ablation_without_certificate_is_inferred():
    """observations_reproduced=False ⇒ warrant is INFERRED, effect nicht kausal."""

def test_ablation_dropping_skill_changes_route_or_reports_no_effect(): ...

def test_inferred_ablation_never_writes_helpful():
    """Kopplung P3→P1: ohne Zertifikat wächst helpful nicht."""
```

**Do-NOT:** keine LLM-as-Judge-Kausalität, keine Shapley-Implementierung in v1
(nur Einzel-Ablation), kein Replay gegen Live-Netzwerk (Stub aus Aufzeichnung).

---

## Reihenfolge und Abhängigkeiten

```
P1 (Zähler)  ──┐
               ├──> P3 schreibt nur mit Zertifikat in P1
P2 (Warrant) ──┼──> P3 setzt Warrant.OBSERVED
               └──> P1-Evidenz landet im geketteten Trail
```

Empfehlung: P2 → P1 → P3. P2 zuerst, weil P1 sonst Evidenz in einen veränderbaren Trail
schreibt, und P3 ohne P2 nicht zwischen `OBSERVED` und `INFERRED` unterscheiden kann.

## Was das **nicht** leistet

- Keine neue Einzigartigkeit auf Feature-Ebene (siehe Prior-Art-Abschnitt im Digest).
- Kein Kernel-Fortschritt im Sinne von Kategorie A, solange nur gezählt und gekettet wird.
- Kein Ersatz für `memory.build_retrieval_context()` oder `tool_policy`.
