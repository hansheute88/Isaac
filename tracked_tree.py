#!/usr/bin/env python3
"""Fingerabdruck des getrackten Baums außerhalb von `data/` (Zyklus 19).

Zweck: beweisen, dass ein Testlauf **keine getrackte Datei** verändert — nicht
nur `data/` nicht. Die Dateiliste kommt aus `git ls-files`, nicht aus einer
gepflegten Liste; damit ist eine neue Datei automatisch mit drin, und eine
vergessene kann es nicht geben.

    python3 tracked_tree.py                     # JSON: Kopf, Status, Dateien
    python3 tracked_tree.py --kurz              # nur der Baum-Hash
    python3 tracked_tree.py --basis /tmp/vor.json
    python3 tracked_tree.py --vergleich /tmp/vor.json   # Exit 1 bei Befund

`--vergleich` nennt jede Abweichung einzeln (`geaendert`, `neu`, `entfernt`,
`status`) — ein stiller Seiteneffekt ist damit nicht mehr möglich, sondern ein
benannter Befund. Exit-Codes: 0 = kein Befund, 1 = Abweichung, 2 = Aufruf- oder
git-Fehler.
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


def fingerprint(wurzel: str | Path | None = None) -> dict:
    """Pfade, Größen und SHA-256 aller getrackten Dateien außerhalb `data/`."""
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
    h = hashlib.sha256()
    for eintrag in eintraege:
        h.update(f"{eintrag['pfad']}\0{eintrag['bytes']}\0{eintrag['sha256']}\n".encode("utf-8"))
    return {"wurzel": str(basis), "dateien": len(eintraege),
            "baum_sha256": h.hexdigest(), "status": status(basis),
            "eintraege": eintraege}


def vergleiche(basis: dict, jetzt: dict) -> list[dict]:
    """Benannte Abweichungen zwischen zwei Ständen — leer heißt: unverändert."""
    alt = {e["pfad"]: e for e in basis.get("eintraege") or []}
    neu = {e["pfad"]: e for e in jetzt.get("eintraege") or []}
    befunde: list[dict] = []
    for pfad in sorted(set(neu) - set(alt)):
        befunde.append({"art": "neu", "pfad": pfad,
                        "detail": "steht jetzt im getrackten Baum"})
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fingerabdruck des getrackten Baums (ohne data/)")
    parser.add_argument("--wurzel", default=str(ROOT), help="Repo-Wurzel (Default: hier)")
    parser.add_argument("--kurz", action="store_true", help="nur der Baum-Hash")
    parser.add_argument("--basis", help="aktuellen Stand als JSON in diese Datei schreiben")
    parser.add_argument("--vergleich", help="diesen Basisstand gegen den jetzigen Stand prüfen")
    args = parser.parse_args(argv)

    try:
        jetzt = fingerprint(Path(args.wurzel).expanduser())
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
            print(f"OK  getrackter Baum unverändert: {jetzt['baum_sha256']}  "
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
