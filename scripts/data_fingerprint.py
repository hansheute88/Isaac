#!/usr/bin/env python3
"""Fingerabdruck von `data/` — Pfade und Inhalte, in einer Zahl.

Zweck (Zyklus 17): beweisen, dass ein Testlauf den echten Beweisbestand nicht
anfasst. Der Abdruck deckt **Pfade und Bytes** ab (nicht mtime — die ändert sich
schon beim Lesen nicht, aber Zeitstempel sind kein Inhalt) und ist deshalb
vor/nach einem Lauf vergleichbar.

    python3 scripts/data_fingerprint.py            # JSON mit Kopf und Dateien
    python3 scripts/data_fingerprint.py --kurz     # nur der Kopf-Hash
    python3 scripts/data_fingerprint.py --pfad DIR # anderer Baum (Default: data)

Exit 0 immer; der Vergleich passiert im Aufrufer (`diff`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fingerprint(target: Path) -> dict:
    """Alle Dateien unter `target` mit Größe und SHA-256, sortiert nach Pfad."""
    dateien: list[dict] = []
    if target.is_dir():
        for pfad in sorted(target.rglob("*")):
            if not pfad.is_file() or pfad.is_symlink():
                continue
            try:
                raw = pfad.read_bytes()
            except OSError as exc:                    # nicht lesbar = Befund, nicht Lücke
                dateien.append({"pfad": str(pfad.relative_to(target)),
                                "bytes": None, "sha256": None, "fehler": str(exc)})
                continue
            dateien.append({"pfad": str(pfad.relative_to(target)),
                            "bytes": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest()})
    h = hashlib.sha256()
    for eintrag in dateien:
        h.update(f"{eintrag['pfad']}\0{eintrag['bytes']}\0{eintrag['sha256']}\n".encode("utf-8"))
    return {"pfad": str(target), "vorhanden": target.is_dir(),
            "dateien": len(dateien), "baum_sha256": h.hexdigest(), "eintraege": dateien}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fingerabdruck eines Datenbaums")
    parser.add_argument("--pfad", default=str(ROOT / "data"),
                        help="zu messender Baum (Default: <repo>/data)")
    parser.add_argument("--kurz", action="store_true", help="nur der Kopf-Hash")
    args = parser.parse_args(argv)

    result = fingerprint(Path(args.pfad).expanduser())
    if args.kurz:
        print(result["baum_sha256"])
        return 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
