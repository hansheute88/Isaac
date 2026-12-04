#!/usr/bin/env python3
"""Fingerabdruck eines Baums — getrackter Baum (ohne `data/`) **oder** `data/`.

Ein Werkzeug für beide Beweise (Zyklus 20; vorher `tracked_tree.py` und
`scripts/data_fingerprint.py`):

* **getrackter Baum** (Default) — die Dateiliste kommt aus `git ls-files`, nicht
  aus einer gepflegten Liste. Damit ist eine neue Datei automatisch mit drin,
  und eine vergessene kann es nicht geben. `data/` ist ausgenommen, weil der
  laufende Kernel dort schreibt; dafür gibt es den zweiten Modus.
* **`data/`** (`--baum data`) — Pfade und Bytes des Laufzeitbestands. Nur bei
  gestopptem Kernel aussagekräftig, sonst schreibt der Kernel selbst mit.

Beide Modi liefern dieselbe Form (Kopf, `eintraege`, Baum-Hash) und werden von
demselben `vergleiche()` geprüft — ein stiller Seiteneffekt ist damit ein
benannter Befund, keine Vermutung.

    python3 tracked_tree.py                            # getrackter Baum, JSON
    python3 tracked_tree.py --kurz                     # nur der Baum-Hash
    python3 tracked_tree.py --baum data --kurz         # data/ in einer Zeile
    python3 tracked_tree.py --basis /tmp/vor.json
    python3 tracked_tree.py --vergleich /tmp/vor.json  # Exit 1 bei Befund

Exit-Codes: 0 = kein Befund, 1 = Abweichung, 2 = Aufruf- oder git-Fehler.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

#: Bäume, die absichtlich außerhalb des Vergleichs stehen (Laufzeitbestand).
AUSGENOMMEN = ("data/",)


def _git(*args: str, wurzel: Path) -> str:
    proc = subprocess.run(["git", *args], cwd=str(wurzel),
                          capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()[:300]}")
    return proc.stdout


def getrackte_dateien(wurzel: str | Path | None = None) -> list[str]:
    """Alle getrackten Pfade (POSIX, relativ zur Wurzel), ohne `data/`."""
    basis = Path(wurzel or ROOT)
    roh = _git("ls-files", "-z", wurzel=basis)
    pfade = [p for p in roh.split("\0") if p]
    return sorted(p for p in pfade if not p.startswith(AUSGENOMMEN))


def status(wurzel: str | Path | None = None, unversioniert: bool = False) -> list[str]:
    """`git status --porcelain`; standardmäßig nur getrackte Änderungen."""
    basis = Path(wurzel or ROOT)
    args = ["status", "--porcelain"]
    if not unversioniert:
        args.append("--untracked-files=no")
    return [zeile for zeile in _git(*args, wurzel=basis).splitlines() if zeile.strip()]


def _hash_eintraege(eintraege: list[dict]) -> str:
    h = hashlib.sha256()
    for eintrag in eintraege:
        h.update(f"{eintrag['pfad']}\0{eintrag['bytes']}\0{eintrag['sha256']}\n".encode("utf-8"))
    return h.hexdigest()


def fingerprint(wurzel: str | Path | None = None) -> dict:
    """Getrackter Baum: Pfade, Größen und SHA-256 aller Dateien außerhalb `data/`."""
    basis = Path(wurzel or ROOT)
    eintraege: list[dict] = []
    for rel in getrackte_dateien(basis):
        pfad = basis / rel
        try:
            raw = pfad.read_bytes()
        except OSError as exc:                     # nicht lesbar = Befund, nicht Lücke
            eintraege.append({"pfad": rel, "bytes": None, "sha256": None, "fehler": str(exc)})
            continue
        eintraege.append({"pfad": rel, "bytes": len(raw),
                          "sha256": hashlib.sha256(raw).hexdigest()})
    return {"art": "getrackt", "wurzel": str(basis), "dateien": len(eintraege),
            "baum_sha256": _hash_eintraege(eintraege), "status": status(basis),
            "eintraege": eintraege}


def verzeichnis_fingerprint(ziel: str | Path) -> dict:
    """Ein Verzeichnisbaum: alle Dateien mit Größe und SHA-256, sortiert nach Pfad."""
    basis = Path(ziel)
    eintraege: list[dict] = []
    if basis.is_dir():
        for pfad in sorted(basis.rglob("*")):
            if not pfad.is_file() or pfad.is_symlink():
                continue
            try:
                raw = pfad.read_bytes()
            except OSError as exc:                 # nicht lesbar = Befund, nicht Lücke
                eintraege.append({"pfad": str(pfad.relative_to(basis)),
                                  "bytes": None, "sha256": None, "fehler": str(exc)})
                continue
            eintraege.append({"pfad": str(pfad.relative_to(basis)), "bytes": len(raw),
                              "sha256": hashlib.sha256(raw).hexdigest()})
    return {"art": "verzeichnis", "pfad": str(basis), "vorhanden": basis.is_dir(),
            "dateien": len(eintraege), "baum_sha256": _hash_eintraege(eintraege),
            "eintraege": eintraege}


def data_fingerprint(wurzel: str | Path | None = None) -> dict:
    """`data/` unter der Repo-Wurzel — der Laufzeitbestand, den Tests nicht anfassen."""
    return verzeichnis_fingerprint(Path(wurzel or ROOT) / "data")


def vergleiche(basis: dict, jetzt: dict) -> list[dict]:
    """Benannte Abweichungen zwischen zwei Ständen — leer heißt: unverändert.

    Gilt für beide Arten: beim getrackten Baum werden zusätzlich neue
    `git status`-Zeilen gemeldet, die kein Dateiinhalt erklärt.
    """
    alt = {e["pfad"]: e for e in basis.get("eintraege") or []}
    neu = {e["pfad"]: e for e in jetzt.get("eintraege") or []}
    befunde: list[dict] = []
    for pfad in sorted(set(neu) - set(alt)):
        befunde.append({"art": "neu", "pfad": pfad,
                        "detail": "steht jetzt im Baum"})
    for pfad in sorted(set(alt) - set(neu)):
        befunde.append({"art": "entfernt", "pfad": pfad, "detail": "fehlt jetzt"})
    for pfad in sorted(set(alt) & set(neu)):
        vorher, nachher = alt[pfad].get("sha256"), neu[pfad].get("sha256")
        if vorher != nachher:
            befunde.append({"art": "geaendert", "pfad": pfad,
                            "detail": f"{str(vorher)[:12]}… → {str(nachher)[:12]}…"})
    # Eine geänderte Datei ist schon als `geaendert` benannt (Inhalt ist der
    # Beweis, `git status` die Sicht des Repos) — kein zweiter Eintrag dafür.
    gemeldet = {b["pfad"] for b in befunde}
    for zeile in sorted(set(jetzt.get("status") or []) - set(basis.get("status") or [])):
        pfad = zeile[3:].strip() or zeile
        if pfad in gemeldet:
            continue
        befunde.append({"art": "status", "pfad": pfad, "detail": zeile})
    return befunde


def _stand(ziel: str | None, wurzel: Path) -> dict:
    """Default: getrackter Baum; `--baum` misst ein Verzeichnis (`data` = `<repo>/data`)."""
    if not ziel:
        return fingerprint(wurzel)
    pfad = Path(ziel).expanduser()
    if not pfad.is_absolute():
        pfad = wurzel / pfad
    return verzeichnis_fingerprint(pfad)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fingerabdruck des getrackten Baums (ohne data/) oder eines Verzeichnisses")
    parser.add_argument("--wurzel", default=str(ROOT), help="Repo-Wurzel (Default: hier)")
    parser.add_argument("--baum", help="Verzeichnis statt getracktem Baum messen (z. B. data)")
    parser.add_argument("--kurz", action="store_true", help="nur der Baum-Hash")
    parser.add_argument("--basis", help="aktuellen Stand als JSON in diese Datei schreiben")
    parser.add_argument("--vergleich", help="diesen Basisstand gegen den jetzigen Stand prüfen")
    args = parser.parse_args(argv)

    wurzel = Path(args.wurzel).expanduser()
    try:
        jetzt = _stand(args.baum, wurzel)
    except (RuntimeError, OSError) as exc:
        print(f"FEHLER  {exc}", file=sys.stderr)
        return 2

    if args.basis:
        Path(args.basis).write_text(json.dumps(jetzt, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
        print(f"{jetzt['baum_sha256']}  ({jetzt['dateien']} Dateien)  → {args.basis}")
        return 0

    if args.vergleich:
        try:
            basis = json.loads(Path(args.vergleich).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FEHLER  Basisstand nicht lesbar: {exc}", file=sys.stderr)
            return 2
        befunde = vergleiche(basis, jetzt)
        if not befunde:
            was = "getrackter Baum" if jetzt.get("art") == "getrackt" else str(jetzt.get("pfad"))
            print(f"OK  {was} unverändert: {jetzt['baum_sha256']}  "
                  f"({jetzt['dateien']} Dateien)")
            return 0
        print(f"ABWEICHUNG  {len(befunde)} Befund(e) gegen {args.vergleich}:")
        for befund in befunde:
            print(f"  [{befund['art']}] {befund['pfad']} — {befund['detail']}")
        return 1

    if args.kurz:
        print(jetzt["baum_sha256"])
        return 0
    print(json.dumps(jetzt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
