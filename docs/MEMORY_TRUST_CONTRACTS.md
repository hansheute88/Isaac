# Memory Trust Contracts (Phase 1 — Memory Admission)

Gilt fuer den Stand auf `feature/research-radar-memory-admission-stale-policy-20261223`.
Nicht jede Speicherart nutzt epistemische Admission; jede Ausnahme braucht einen
dokumentierten Vertrag.

## 1. Epistemic Memory (`epistemic_memories`)

| Frage | Antwort |
|---|---|
| Welche Daten? | `key`, `value`, `epistemic_class`, `source`, `confidence`, `admission_status`, `admission_evidence` |
| Wer darf schreiben? | `add_epistemic_memory()` (immer `TENTATIVE`), `admit_epistemic_memory()` (Statuswechsel), `mark_contradicted()` / `resolve_contradiction()` (→ `REVOKED`), `mark_verified()` (nur `ADMITTED`), `link_evidence_to_memory()` |
| Vertrauensstatus | Standard `TENTATIVE`. `ADMITTED` nur nach bestandener Admission. `REJECTED` bei jedem fehlgeschlagenen Gate. `REVOKED` nach Widerspruch. |
| Validierung | Admission-Gates: Source-ID vorhanden, SHA-256 des Quelltexts stimmt, Zitat wörtlich in Quelle, Claim wörtlich im Zitat, kein negierender Widerspruch, `trusted_source is True`, registrierter Semantik-Verifier liefert `supported`. |
| Verifier-Vertrag | `register_semantic_verifier(verifier_id, version=, method=, evaluator=)` registriert eine Prüfinstanz im Prozess. Der Aufrufer liefert nur `verifier_id` und eine Behauptung (`semantic_verification`); das Urteil kommt ausschließlich vom registrierten Evaluator. Das Ergebnis wird mit `verifier_id`, Version, Methode, Claim-/Quote-/Source-Hash und `verification_record_hash` in `admission_evidence` gebunden. Fehlender, unbekannter, abstürzender oder ablehnender Verifier ⇒ `REJECTED` (fail-closed). Ohne registrierten Verifier bleibt Admission zu. |
| Abruf | `search_epistemic_memories()` liefert nur `ADMITTED` (Default `include_unadmitted=False`). `build_retrieval_context()` / `format_retrieval_context()` und der DIVA-Bias-Pfad in `search_facts()` nutzen nur diesen Default. `get_epistemic_memory(id|key)` ist ein direkter Einzel-Lookup (Admin/Test) und kein Retrieval-Pfad. |
| Migration | Alte Zeilen ohne Admission-Spalten erhalten per `_migrate_epistemic_memories()` `admission_status='TENTATIVE'`; keine automatische Privilegierung. |

## 2. Facts (`facts`) — `set_fact()`

| Frage | Antwort |
|---|---|
| Welche Daten? | `key`, `value`, `source`, `confidence`, `provenance` (source/agent/tool/session/origin), `valid_from`, `valid_until` |
| Wer darf schreiben? | `set_fact()`, `update_fact_confidence()`, `resolve_fact_conflict()`, `delete_facts_matching()` (intern/owner). |
| Vertrauensstatus | Kein epistemischer Admission-Status. Herkunft ist sichtbar (`provenance`), Zeitgültigkeit wird geprüft (`validity`/`stale`). Owner-Quelle (`steffen`/`owner`) setzt `confidence=1.0` und löst offene Konflikte auf. |
| Validierung | Abweichender Wert einer Nicht-Owner-Quelle erzeugt append-only `fact_conflicts` + `development_events` statt stillem Merge. Preferenz-Keys werden ohne Owner auf `<= 0.65` begrenzt. |
| Abruf | `get_fact_record()` (mit `provenance`/`validity`/`conflict`), `search_facts()` (Mindestkonfidenz, abgelaufene Fakten ans Ende), `build_retrieval_context()` markiert `stale` und `KONFLIKT`. `set_fact()` erzeugt keinen Eintrag in `epistemic_memories`. |
| Grenze | Ein Fact ist kein `ADMITTED`-Wissen; er ist immer mit Herkunft und Gültigkeit sichtbar und wird nicht als epistemischer Nachweis ausgegeben. |

## 3. Procedure Memory (`task_procedures`) — `upsert_procedure()`

| Frage | Antwort |
|---|---|
| Welche Daten? | `signature`, `task_type`, `intent_hint`, `keywords`, `tools_used`, `reliability`, `metadata` (inkl. `policy_fingerprint`, `policy_binding_status`) |
| Wer darf schreiben? | `upsert_procedure()`, `record_task_outcome()` |
| Vertrauensstatus | Kein epistemischer Admission-Status. Wiederverwendung ist an den R/W/X-Policy-Fingerprint gebunden (Phase 2). Werkzeug-Prozeduren ohne/abweichendem Fingerprint werden in `search_procedures()` blockiert. |
| Validierung | `policy_fingerprint()` über den aktuellen Policy-Snapshot; gemischte/fehlende Fingerprints im Decision Trace ⇒ `unbound`/`mixed`, keine Freigabe. |
| Abruf | `search_procedures()` (frischegebunden), `list_procedures()` (Admin-Liste, ohne Prompt-Nutzung), `_procedure_hints_for_prompt()` / `owner_procedure_hints_for_prompt()`. |

## 4. Preferences / Directives / Context

| Pfad | Vertrag |
|---|---|
| `directives` (`save_directive`, `revoke_directive`) | Owner-kontrolliert, `active=1`; kein epistemischer Status. |
| `preferences_context` | Abgeleitet aus aktiven Direktiven und Fakten mit Präferenz-Key (Mindestkonfidenz, nicht `stale`). Keine eigene Tabelle. |
| `conversations` (`add_conversation`) | Gesprächsverlauf mit `role`/`ts`/`task_id`; kein Fakten- oder Admission-Status. |
| `task_results` (`save_task_result`) | Komprimierte Ergebnisse mit `score`; nur als Referenz mit Altersmarkierung im Retrieval. |
| Externe Adapter (`external_memory`, Mem0/Cognee/Letta) | Standardmäßig aus (opt-in), fail-soft; Treffer landen nur in `semantic_context`/`preferences_context` und werden nicht als `ADMITTED`-Epistemic-Eintrag gespeichert. |
| Vektor-Memory (`vector_memory`) | Optional (`ISAAC_DISABLE_VECTOR_MEMORY=1` deaktiviert); liefert nur `semantic_context`, kein Admission-Status. |

## 5. Bekannte Grenzen (Phase 1, nicht Teil der Korrektur)

- `trusted_source` ist eine explizite Aufrufer-Erklärung; eine registrierte
  Quellen-Registry existiert noch nicht.
- Semantische Verifier müssen von vertrauenswürdigem Prozesscode registriert
  werden; es gibt keinen vorkonfigurierten Verifier (fail-closed by default).
- `get_epistemic_memory()` liefert Einträge unabhängig vom Status
  (Einzel-Lookup, kein Retrieval-Kontext).
