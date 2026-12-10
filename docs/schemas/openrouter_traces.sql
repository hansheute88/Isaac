-- openrouter_traces — Ziel-Tabelle für Modell-Aufrufe aus dem DecisionTrace.
--
-- Zweck: eine Zeile pro EXECUTION-Trace-Eintrag eines LLM-Aufrufs (heute
-- OpenRouter), damit portable Exporte in BigQuery auswertbar sind. Die Zeile
-- entsteht aus to_portable_export(): die Tokens werden als Zahlen abgelegt,
-- alles Übrige (inklusive gen_ai.*-Aliase) landet redigiert in `attributes`.
--
-- Mapping (siehe decision_trace.build_execution_llm_trace_data):
--   prompt_tokens     <- data.input_tokens
--   completion_tokens <- data.output_tokens
--   total_tokens      <- data.total_tokens (Summe aus input + output)
--   attributes        <- restliches data-Objekt, sensible Keys redigiert
--
-- Referenz, kein Deploy: dieses DDL beschreibt das Ziel-Schema.

CREATE TABLE IF NOT EXISTS `openrouter_traces` (
  `request_id` STRING OPTIONS (description = "Trace- und Request-ID des Laufs"),
  `sequence` INT64 OPTIONS (description = "Reihenfolge des Eintrags im Trace"),
  `event_id` STRING OPTIONS (description = "Eindeutige ID des Trace-Eintrags"),
  `ts` TIMESTAMP OPTIONS (description = "Zeitpunkt des Eintrags"),
  `phase` STRING OPTIONS (description = "TracePhase, hier immer 'execution'"),
  `event` STRING OPTIONS (description = "Ereignisname, hier 'model_call'"),
  `provider` STRING OPTIONS (description = "Provider, z. B. 'openrouter'"),
  `model` STRING OPTIONS (description = "Angefragtes Modell"),
  `latency_ms` FLOAT64 OPTIONS (description = "Dauer des Modellaufrufs in ms"),
  `prompt_tokens` INT64 OPTIONS (description = "Eingabe-Tokens als Zahl (aus input_tokens)"),
  `completion_tokens` INT64 OPTIONS (description = "Ausgabe-Tokens als Zahl (aus output_tokens)"),
  `total_tokens` INT64 OPTIONS (description = "Summe Eingabe + Ausgabe als Zahl"),
  `prompt_chars` INT64 OPTIONS (description = "Zeichen der Eingabe"),
  `response_chars` INT64 OPTIONS (description = "Zeichen der Antwort"),
  `ok` BOOL OPTIONS (description = "Aufruf erfolgreich"),
  `error` STRING OPTIONS (description = "Fehlertext, falls der Aufruf scheiterte"),
  `attributes` JSON OPTIONS (description = "Restliches Trace-Objekt inkl. gen_ai.*, sensible Keys redigiert")
);
