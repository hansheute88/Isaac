"""Isolation der Testläufe vom echten Bestand (Zyklus 17, Kategorie E).

Ein Suite-Lauf darf `data/` nicht anfassen. Diese Datei legt beim **Import**
ein prozess-eigenes Temp-Verzeichnis an und richtet alle Pfade dorthin, die die
Laufzeit aus Umgebungsvariablen liest:

| Variable | Inhalt |
|---|---|
| `ISAAC_DATA_DIR` | Datenbank, Audit, Gedächtnis, Gewichte, Blocker-Log |
| `ISAAC_EVIDENCE_DIR` | geschriebene Belege |
| `ISAAC_EVIDENCE_KEY_DIR` | Signaturschlüssel und Pin |
| `ISAAC_EVIDENCE_BACKUP_DIR` | zweite Ablage des Schlüssels |

Ist `ISAAC_DATA_DIR` von außen gesetzt (CI, `evals/eval_runner.py`), gilt diese
Vorgabe: der Helfer erfindet dann nichts und räumt auch nichts weg. Das eigene
Verzeichnis verschwindet per `atexit` — auch nach einem Fehlschlag bleibt nichts
liegen.

Ein Testmodul bindet die Isolation mit einer Zeile ein, **vor** dem ersten
Projekt-Import:

    import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR in ein Temp-Verzeichnis
"""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

#: Wurzel des prozess-eigenen Baums (`None`, wenn von außen vorgegeben).
WURZEL: Path | None = None
#: Ob dieser Prozess selbst isoliert hat (statt einer Vorgabe zu folgen).
ISOLIERT = False


def _anlegen(prefix: str) -> Path:
    pfad = Path(tempfile.mkdtemp(prefix=prefix))
    atexit.register(shutil.rmtree, str(pfad), True)
    return pfad


def isolate_test_data(namespace: str = "suite") -> Path | None:
    """Richtet die Laufzeit auf ein Temp-Verzeichnis; idempotent, respektiert Vorgaben."""
    global WURZEL, ISOLIERT
    if WURZEL is not None or ISOLIERT:
        return WURZEL
    if (os.getenv("ISAAC_DATA_DIR") or "").strip():
        # Von außen gesetzt: das ist eine bewusste Entscheidung des Aufrufers.
        return None

    WURZEL = _anlegen(f"isaac_testdata_{namespace}_")
    daten = WURZEL / "data"
    daten.mkdir(parents=True, exist_ok=True)
    os.environ["ISAAC_DATA_DIR"] = str(daten)
    for name, unter in (("ISAAC_EVIDENCE_DIR", "evidence"),
                        ("ISAAC_EVIDENCE_KEY_DIR", "evidence_keys"),
                        ("ISAAC_EVIDENCE_BACKUP_DIR", "evidence_backup")):
        os.environ.setdefault(name, str(WURZEL / unter))
    Path(os.environ["ISAAC_EVIDENCE_DIR"]).mkdir(parents=True, exist_ok=True)
    ISOLIERT = True
    return WURZEL


def aktueller_pfad() -> str:
    """Der Pfad, gegen den die Laufzeit gerade schreibt — für Prüfungen im Test."""
    return (os.getenv("ISAAC_DATA_DIR") or "data").strip() or "data"


isolate_test_data()
