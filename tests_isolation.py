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
| `ISAAC_BENCHMARK_SNAPSHOT` | Snapshot des Kernel-Benchmarks (sonst `evals/kernel_benchmark_snapshot.json`, **getrackt**) |

Ist `ISAAC_DATA_DIR` von außen gesetzt (CI, `evals/eval_runner.py`), gilt diese
Vorgabe: der Helfer erfindet dann nichts und räumt auch nichts weg. Das eigene
Verzeichnis verschwindet per `atexit` — auch nach einem Fehlschlag bleibt nichts
liegen.

Ein Testmodul bindet die Isolation mit einer Zeile ein, **vor** dem ersten
Projekt-Import:

    import tests_isolation  # noqa: F401 — ISAAC_DATA_DIR in ein Temp-Verzeichnis

Wer die Zeile vergisst, fällt auf: `ungebundene_module()` liest die Kopfzeilen
aller `tests_*.py` und meldet jedes Modul, das die Isolation nicht **vor** dem
ersten Projekt-Import bindet. Die Wächter-Tests in `tests_dashboard_render.py`
(Block A) und `tests_isaac_runtime_audit.py` (Block B) rufen sie auf.
"""
from __future__ import annotations

import ast
import atexit
import os
import shutil
import tempfile
from pathlib import Path

#: Wurzel des prozess-eigenen Baums (`None`, wenn von außen vorgegeben).
WURZEL: Path | None = None
#: Ob dieser Prozess selbst isoliert hat (statt einer Vorgabe zu folgen).
ISOLIERT = False
#: Wurzel für Artefakte außerhalb von `data/` (entsteht erst beim ersten Bedarf).
ARTEFAKT_WURZEL: Path | None = None


def _anlegen(prefix: str) -> Path:
    pfad = Path(tempfile.mkdtemp(prefix=prefix))
    atexit.register(shutil.rmtree, str(pfad), True)
    return pfad


def _artefakt_ziel() -> Path:
    """Prozess-eigenes Temp-Verzeichnis für Artefakte, die sonst ins Repo fielen."""
    global ARTEFAKT_WURZEL
    if ARTEFAKT_WURZEL is None:
        ARTEFAKT_WURZEL = _anlegen("isaac_testartefakte_")
    return ARTEFAKT_WURZEL


def isolate_test_data(namespace: str = "suite") -> Path | None:
    """Richtet die Laufzeit auf ein Temp-Verzeichnis; idempotent, respektiert Vorgaben."""
    global WURZEL, ISOLIERT
    # Der Benchmark schreibt seine Snapshot-Datei neben sich — also in eine
    # getrackte Datei. Das Ziel wird deshalb immer umgesetzt, auch wenn
    # `ISAAC_DATA_DIR` von außen vorgegeben ist: die Suite fasst keine
    # eingecheckte Datei an.
    os.environ.setdefault("ISAAC_BENCHMARK_SNAPSHOT",
                          str(_artefakt_ziel() / "kernel_benchmark_snapshot.json"))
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


# ── Wächter: jedes Testmodul bindet die Isolation vor dem ersten Projekt-Import ──

def _projektmodule(ordner: Path) -> set[str]:
    """Namen, die in diesem Repo auf ein Modul zeigen — nicht Stdlib, nicht Paket."""
    namen: set[str] = set()
    try:
        eintraege = sorted(ordner.iterdir())
    except OSError:
        return namen
    for pfad in eintraege:
        if pfad.is_file() and pfad.suffix == ".py":
            namen.add(pfad.stem)
        elif pfad.is_dir() and (pfad / "__init__.py").is_file():
            namen.add(pfad.name)
    namen.discard(Path(__file__).stem)
    return {name for name in namen if not name.startswith("tests_")}


def _importnamen(knoten: ast.AST) -> set[str]:
    """Die Top-Level-Namen eines Import-Knotens (`a.b` → `a`)."""
    if isinstance(knoten, ast.Import):
        return {alias.name.split(".")[0] for alias in knoten.names}
    if isinstance(knoten, ast.ImportFrom):
        return {(knoten.module or "").split(".")[0]} - {""}
    return set()


def ungebundene_module(ordner: str | Path | None = None) -> list[dict]:
    """Testmodule ohne Bindung an die Isolation — leer heißt: alle gebunden.

    Geprüft wird die Kopfzeile jeder `tests_*.py`: `import tests_isolation` muss
    vorhanden sein **und** vor dem ersten Import eines Moduls aus diesem Repo
    stehen. Sonst liest `config` beim Import schon `data/`, und die Isolation
    kommt zu spät. Rückgabe ist eine Liste von Befunden mit `datei`, `grund` und
    `zeile`; ein leerer Rückgabewert ist die Zusicherung.
    """
    wurzel = Path(ordner) if ordner else Path(__file__).resolve().parent
    projekt = _projektmodule(wurzel)
    befunde: list[dict] = []
    for datei in sorted(wurzel.glob("tests_*.py")):
        if datei.name == Path(__file__).name:
            continue
        try:
            baum = ast.parse(datei.read_text(encoding="utf-8"), filename=str(datei))
        except (OSError, SyntaxError) as exc:
            befunde.append({"datei": datei.name, "grund": f"nicht lesbar: {exc}",
                            "zeile": None})
            continue
        bindung: ast.stmt | None = None
        erster: ast.stmt | None = None
        for knoten in baum.body:
            namen = _importnamen(knoten)
            if bindung is None and Path(__file__).stem in namen:
                bindung = knoten
            if erster is None and namen & projekt:
                erster = knoten
        if bindung is None:
            befunde.append({"datei": datei.name, "grund": "kein `import tests_isolation`",
                            "zeile": erster.lineno if erster is not None else None})
        elif erster is not None and bindung.lineno > erster.lineno:
            befunde.append({"datei": datei.name,
                            "grund": f"erst nach dem Projekt-Import in Zeile {erster.lineno}",
                            "zeile": bindung.lineno})
    return befunde


isolate_test_data()
