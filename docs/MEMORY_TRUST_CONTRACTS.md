# Memory Trust Contracts (Phase 1 — Memory Admission)

Gilt fuer den Stand auf `fix/memory-admission-stale-reuse-validation-20261224`.
Nicht jede Speicherart nutzt epistemische Admission; jede Ausnahme braucht einen
dokumentierten Vertrag.

## 1. Epistemic Memory (`epistemic_memories`)

| Frage | Antwort |
|---|---|
| Welche Daten? | `key`, `value`, `epistemic_class`, `source`, `confidence`, `admission_status`, `admission_evidence` |
| Wer darf schreiben? | `add_epistemic_memory()` (immer `TENTATIVE`), `admit_epistemic_memory()` (Statuswechsel), `mark_contradicted()` / `resolve_contradiction()` (→ `REVOKED`), `mark_verified()` (nur `ADMITTED`), `link_evidence_to_memory()` |
| Vertrauensstatus | Standard `TENTATIVE`. `ADMITTED` nur nach bestandener Admission. `REJECTED` bei jedem fehlgeschlagenen Gate. `REVOKED` nach Widerspruch. |
| Validierung | Admission-Gates: Source-ID vorhanden, SHA-256 des Quelltexts stimmt, Zitat wörtlich in Quelle, Claim wörtlich im Zitat, kein negierender Widerspruch, expliziter gültiger `policy_fingerprint`, `trusted_source is True` **und** `source_id` + berechneter SHA-256 stimmen exakt mit der lokalen Registry `data/trusted_memory_sources.json` überein, registrierter Semantik-Verifier liefert `supported`. Die Registry wird nur akzeptiert, wenn sie als reguläre Datei ohne Symlink-/Hardlink-Konstruktion vorliegt, dem effektiven POSIX-User gehört, keine Gruppen-/Fremdrechte hat und in einem nicht gruppen-/fremdschreibbaren, ebenfalls diesem User gehörenden Verzeichnis liegt. |
| Verifier-Vertrag | `register_semantic_verifier(verifier_id, version=, method=, evaluator=)` registriert eine Prüfinstanz im Prozess. Der Aufrufer liefert nur `verifier_id` und eine Behauptung (`semantic_verification`); das Urteil kommt ausschließlich vom registrierten Evaluator. Das Ergebnis wird mit `verifier_id`, Version, Methode, Claim-/Quote-/Source-Hash und `verification_record_hash` in `admission_evidence` gebunden. Fehlender, unbekannter, abstürzender oder ablehnender Verifier ⇒ `REJECTED` (fail-closed). Ohne registrierten Verifier bleibt Admission zu. |
| Abruf | `search_epistemic_memories()` liefert standardmäßig nur `ADMITTED`; diese benötigen einen gültigen gespeicherten Fingerprint und einen gültigen, identischen aktuellen Fingerprint **sowie** eine weiterhin registrierte, hash-identische Quelle. Wird die Quelle entfernt, verändert oder die Registry unlesbar/unsicher, verschwindet das Wissen aus dem Such-Retrieval (fail-closed). Der Datenbankstatus wird dadurch nicht automatisch auf `REVOKED` geändert; `get_epistemic_memory(id|key)` bleibt ein direkter Einzel-Lookup (Admin/Test) und ist kein Retrieval-Pfad. `policy_version` ist kein Ersatz für den Fingerprint. `build_retrieval_context()` / `format_retrieval_context()` und der DIVA-Bias-Pfad in `search_facts()` nutzen nur diesen Default. |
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
| Abruf | `search_procedures()` (frischegebunden), `list_procedures()` (Admin-Liste, ohne Prompt-Nutzung), `_procedure_hints_for_prompt()` / `_procedure_hints_and_category_for_prompt()` / `owner_procedure_hints_for_prompt()`. |

### 3.1 Kategorien der Policy-Freshness (Phase 2)

| Kategorie | Beispiele | Fingerprint nötig? | Validierung / Abruf |
|---|---|---|---|
| **Policy-gebunden (Default)** | Werkzeug-Prozeduren, Owner-Tool-Prozeduren (`owner:weather`, `owner:shell`, …), Prozeduren mit Sicherheits-/Governance-Wortlaut, Prozeduren aus `record_task_outcome()` | Ja: gültiger aktueller Fingerprint == gültiger gespeicherter Fingerprint | `search_procedures()` blockt bei fehlend/ungültig/alt/gemischt. Fehlender aktueller Fingerprint blockt alle. |
| **Harmlose persönliche Präferenz** | `task_type`/`procedure_kind == "owner_preference"`, nur `owner:`-Tools, Owner-Kind nicht tool-zuordenbar, kein Sicherheits-/Governance-Wortlaut | Nein (explizit markiert) | Wird ohne Fingerprint zurückgegeben, erzeugt aber **keinen** Tool-Boost und **keine** Kategorie. |
| **Vom Tool-Retrieval ausgeschlossen** | `list_procedures()` (Admin), degraded Prozeduren in Hints, unbekannte Owner-Kinds | n/a | Kein Prompt-Einfluss. |

`policy_fingerprint()` liefert `""` bei fehlender Registry, `integrity.valid != True` oder nicht serialisierbarem Zustand. `""` gilt nie als Übereinstimmung. Die Gleichheit mit dem live berechneten Fingerprint ist autoritativ; gespeicherte Werte müssen dem Format `[A-Za-z0-9][A-Za-z0-9._:-]{2,127}` entsprechen (Produktion: 64-stelliges SHA-256-Hex).

### 3.2 Gemischte Policy-Traces

`record_task_outcome()` prüft **alle** `selected_candidate`-Einträge im Decision Trace. Gebunden wird nur, wenn mindestens ein Eintrag existiert, jeder Eintrag eine `metadata.policy_fingerprint` trägt, alle gültig sind und alle identisch sind. Gemischt, fehlend, ungültig, leerer Trace oder Trace ohne Metadaten ⇒ `policy_binding_status` `mixed`/`unbound`, kein `policy_fingerprint` im gespeicherten Metadatum. Ein alter Fingerprint wird dabei nicht stillschweigend weitergetragen.

### 3.3 Lifecycle-Diagnostik

`search_procedures()` und die Hint-Pfade füllen ein `diagnostics`-Dict mit: `procedure_memory_found`, `procedure_memory_evaluated`, `procedure_memory_selected`, `procedure_memory_blocked_policy_mismatch`, `procedure_memory_blocked_unbound`, `procedure_memory_blocked_invalid`, `procedure_memory_blocked_missing_current_policy`, `procedure_memory_harmless_preference_allowed`, `stale_memory_found`, `stale_memory_blocked`, `stale_memory_selected`, `unbound_memory_blocked`, `procedure_hints_procedures_used`, `procedure_hints_tools`, `procedure_hints_injected`, `procedure_hints_owner_procedures_used`, `procedure_hints_category_from_owner`. `select_live_tool_for_task()` schreibt `procedure_memory_evaluated` in den Decision Trace und `policy_fingerprint`/`procedure_memory`/`procedure_hints_used` in die Auswahlmetadaten (`selected_candidate`). Der Executor schreibt `tool_authorization_decided`, `execution_started` und `execution_succeeded`/`execution_failed`/`constitution_blocked`.

### 3.4 Adaptive Auswahl (Phase 4, Abschnitt 19)

`search_procedures()` und die Hint-Pfade bewerten policy-geprüfte Kandidaten mit
`procedure_selection_factors()` (`procedure_memory.py`):

| Faktor | Messgröße | Begründung / Weglassen (Ablation) |
|---|---|---|
| Relevanz | Keyword-/Hinweis-Überlappung mit der Aufgabe | Bestehender Faktor; ohne ihn gewinnt ein unpassender Hochvertrauens-Eintrag (`test_relevance_factor_is_necessary`). |
| Vertrauensstatus | 0,7 × `reliability` + 0,3 × Evidenz, Mindest-Reliabilität 0,45 für Hints | Darf nicht durch Relevanz ersetzt werden; ohne Vertrauen gewinnt ein relevanter Niedrigvertrauens-Eintrag (`test_trust_cannot_be_replaced_by_relevance`, Szenario `trust_guard`). |
| Nachgewiesene Erfolgsquote | Laplace-geglättete Quote `(success+1)/(success+failure+2)` | Bestraft brüchige Evidenz; häufige Nutzung allein ist kein Wahrheitsbeweis (`test_success_evidence_beats_raw_reliability`, `test_frequent_use_is_not_truth`, Szenario `evidence`). |
| Aktualität | `1/(1+Alter_Tage/90)` der letzten Evidenz | Alte Verfahren verlieren gegen aktuelle Evidenz; ohne Faktor gewinnt die alte Prozedur (`test_recency_factor_is_necessary`, Szenario `recency`). |
| Unsicherheit | `degraded` ⇒ ursachenspezifischer Faktor aus `FAILURE_CAUSE_WEIGHTS` (`timeout` 0,25 · `permission` 0,50 · `not_found` 0,35 · `network` 0,40 · `unknown` 0,75; Altbestand ohne Ursache ⇒ `unknown`) und kein Tool-Hint | Unsicherheit bleibt sichtbar (Risiko im Retrieval-Kontext, Diagnose `procedure_hints_degraded_suppressed`); `record_task_outcome()`/`record_owner_action_outcome()` speichern `last_failure_cause` in den Metadaten; ohne Faktor wird die degradierte Prozedur genutzt (Szenario `uncertainty`). |
| Kontextkosten | Höchstens `PROCEDURE_HINT_TOP_K=3` Tool-Hints | Kostendeckel ohne Entscheidungsverlust; ohne Deckel 6 statt 3 Hinweise (Szenario `context_cost`). |
| Policy-Freshness | Hartes Gate vor jeder Bewertung | Nicht abschaltbar, nicht durch Score überstimmbar; veraltete Prozedur bleibt blockiert (`test_policy_freshness_is_a_hard_gate_not_a_score`, Szenario `policy_freshness`). |

Nicht neu eingeführt: Quellenqualität und Widerspruchsstatus bleiben im Facts-Pfad
(`source`/`confidence`/`conflict` in `build_retrieval_context()`); Prozeduren
führen dafür keine belastbaren Daten und erhalten keinen künstlichen Faktor.
Retrieval-Auswahl und Ausführungsautorisierung bleiben getrennt: die Auswahl
emittiert nur `procedure_memory_evaluated`/`selected_candidate`, die Autorisierung
`tool_authorization_decided` im Executor. Standard ist adaptiv; `ISAAC_ADAPTIVE_SELECTION=0`
stellt die bisherige Baseline für Vergleiche wieder her.

## 4. Preferences / Directives / Context

| Pfad | Vertrag |
|---|---|
| `directives` (`save_directive`, `revoke_directive`) | Owner-kontrolliert, `active=1`; kein epistemischer Status. |
| `preferences_context` | Abgeleitet aus aktiven Direktiven und Fakten mit Präferenz-Key (Mindestkonfidenz, nicht `stale`). Keine eigene Tabelle. |
| `conversations` (`add_conversation`) | Gesprächsverlauf mit `role`/`ts`/`task_id`; kein Fakten- oder Admission-Status. |
| `task_results` (`save_task_result`) | Komprimierte Ergebnisse mit `score`; nur als Referenz mit Altersmarkierung im Retrieval. |
| Externe Adapter (`external_memory`, Mem0/Cognee/Letta) | Standardmäßig aus (opt-in), fail-soft; Treffer landen nur in `semantic_context`/`preferences_context` und werden nicht als `ADMITTED`-Epistemic-Eintrag gespeichert. |
| Vektor-Memory (`vector_memory`) | Optional (`ISAAC_DISABLE_VECTOR_MEMORY=1` deaktiviert); liefert nur `semantic_context`, kein Admission-Status. |

## 5. Bekannte Grenzen (Phase 1)

- `trusted_source=True` ist allein kein Vertrauensnachweis. Admission verlangt zusätzlich einen exakten Treffer in `data/trusted_memory_sources.json` (Schema `isaac.trusted_memory_sources.v1`, `sources.<source_id>.sha256`). Es wird keine Registry und keine Quelle automatisch angelegt oder freigegeben. Die Registry muss manuell gepflegt werden; Datei: regulär, Eigentümer = effektive POSIX-UID des Isaac-Prozesses, Modus ohne Gruppen-/Fremdrechte (typisch `0600`), genau ein Hardlink; Verzeichnis: gleicher Eigentümer, nicht gruppen-/fremdschreibbar. Symlink-Pfade, FIFO-/Sonderdateien, fehlerhafte/mehrdeutige JSON-Dokumente, Dateien über 1 MiB und Plattformen ohne die benötigten POSIX-Prüfungen werden fail-closed abgelehnt. Das Datenverzeichnis darf nicht über Symlinks erreicht werden.
- **Sicherheitsgrenze:** Diese OS-Prüfungen schützen gegen andere lokale Benutzer und versehentliche Pfadmanipulation. Sie isolieren Isaac nicht von einem Angreifer mit derselben effektiven UID: Ein solcher Prozess kann die Registry weiterhin verändern. Auch der Hash beweist weder Herausgeberidentität noch Wahrheit des Inhalts. Für echte Owner-Authentifizierung gegenüber einem kompromittierten Isaac-Prozess braucht es eine Signatur, deren privater Schlüssel außerhalb von Isaacs Prozess-/OS-Rechten liegt (z. B. separater Owner-Dienst oder hardwaregestützte Freigabe). Native Windows wird derzeit fail-closed behandelt; Linux/Termux/WSL sind der unterstützte Prüfpfad.
- Entfernen oder Ändern eines Registry-Eintrags blockiert die weitere Such-Wiederverwendung, setzt den SQLite-Status aber nicht automatisch auf `REVOKED`. Ein direkter `get_epistemic_memory()`-Lookup kann den gespeicherten Datensatz weiterhin anzeigen.
- Semantische Verifier müssen von vertrauenswürdigem Prozesscode registriert
  werden; es gibt keinen vorkonfigurierten Verifier (fail-closed by default).
- `get_epistemic_memory()` liefert Einträge unabhängig vom Status
  (Einzel-Lookup, kein Retrieval-Kontext).

## 6. Bestehende `ADMITTED`-Zeilen: Behandlung, Migration und Rückfallweg

### 6.1 Behandlung im laufenden Betrieb

Der Datenbankstatus wird durch die neuen Prüfungen nicht verändert. Eine Zeile
bleibt in SQLite `ADMITTED`, wird aber aus dem Retrieval herausgefiltert
(`search_epistemic_memories()`, `build_retrieval_context()` und die weiteren
Retrieval-Pfade), wenn eine der folgenden Bedingungen zutrifft:

| Fehlender oder ungültiger Nachweis | Verhalten |
|---|---|
| Kein `source_trust`-Objekt in `admission_evidence` (Altzeile) | Retrieval blockiert. `trusted_source is True` allein genügt nicht. |
| Kein gültiger `policy_fingerprint` in `admission_evidence` | Retrieval blockiert. Kein Fallback auf `policy_version`. |
| `source_id`/`source_hash` fehlt in der Registry, oder Eintrag, Datei oder Verzeichnis ist ungültig, geändert oder nicht lesbar | Retrieval blockiert. |

Diese Zeilen werden weder automatisch auf `REVOKED` gesetzt noch gelöscht oder
umgeschrieben. Es gibt keine automatische Vertrauensaufwertung. Ein direkter
`get_epistemic_memory()`-Lookup zeigt den gespeicherten Datensatz weiterhin
(Admin/Test, kein Retrieval-Pfad). Fail-closed bleibt unverändert.

### 6.2 Migrationsweg

- `_migrate_epistemic_memories()` ist additiv: Sie ergänzt fehlende Spalten und
  startet alte Zeilen als `TENTATIVE`. Sie setzt niemals `ADMITTED` und füllt
  weder `source_trust` noch `policy_fingerprint` noch Registry-Einträge.
- Es gibt keine automatische Sammel-Migration. Bestehende Inhalte werden nur
  bewusst und einzeln neu aufgenommen: Quelle manuell in
  `data/trusted_memory_sources.json` mit exaktem `source_id` und SHA-256
  eintragen, danach `admit_epistemic_memory()` mit Quelltext, Hash, wörtlichem
  Zitat, gültigem `policy_fingerprint` und registriertem Semantik-Verifier
  ausführen. Erst eine bestandene Admission erzeugt ein neues `source_trust`.
- Ohne diese Neu-Admission bleibt die Zeile aus dem Retrieval ausgeschlossen.
  Inhalte dürfen nicht durch direktes Schreiben in `admission_evidence` oder
  durch Absenken der Prüfungen wieder sichtbar gemacht werden.

### 6.3 Rückfallweg

- **Betrieb:** Für Inspektion oder manuelle Prüfung bleibt der direkte Lookup
  `get_epistemic_memory(id|key)` verfügbar. Für die reguläre Nutzung führt der
  Weg über die dokumentierte Neu-Admission, nicht über eine Umgehung des
  Gates.
- **Code:** Die Änderungen sind additiv. Die SQLite-Spalten bleiben unverändert;
  neue Schlüssel in `admission_evidence` (insbesondere `source_trust`) sind
  JSON-Erweiterungen. Ein Zurückrollen auf einen älteren Commit braucht daher
  keine Datenbank-Rückmigration. Die alten Zeilen bleiben lesbar und werden von
  älterem Code mit dessen früheren, schwächeren Prüfungen behandelt. Ein
  solches Rollback ist eine bewusste Betreiberentscheidung und ändert die
  Fail-closed-Semantik dieses Branches nicht.
