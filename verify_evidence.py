"""Prüft ein Belegblatt gegen sein Manifest — ohne Dashboard und ohne Server.

Aufruf:

    python verify_evidence.py workspace/evidence/beleg-20261201-120000.md
    python verify_evidence.py /tmp/kopie.md --manifest /tmp/kopie.manifest.json
    python verify_evidence.py datei.md --json
    python verify_evidence.py alt.md --legacy          # nur Integrität, keine Herkunft
    python verify_evidence.py datei.md --key-id abeb66df49b49825
    python verify_evidence.py datei.md --pin-file data/evidence_key_id.pin
    python verify_evidence.py datei.md --no-pin            # Pin-Datei bewusst ignorieren
    python verify_evidence.py datei.md --tsa-ca freetsa-cacert.pem

Der erwartete `key_id` kommt aus `--key-id`, sonst aus `--pin-file`, sonst aus
`data/evidence_key_id.pin`. Ist einer hinterlegt und die Signatur stammt von
einem anderen Schlüssel, ist das ein eigener Befund (`identitaet`) mit beiden
Werten und Exit 1. Ohne Pin steht ausdrücklich da, dass Unversehrtheit belegt
ist, Urheberschaft nicht.

Geprüft wird:

1. `md_sha256` — der SHA-256 der Datei gegen den Wert im Manifest
2. `bytes` — die Dateigröße
3. die Zahlen im Blatt gegen die im Manifest deklarierten
4. der Kettenkopf: jedes Glied wird aus `id|ts|checks|denied|allowed|quelle|prev`
   neu gerechnet; eine Änderung, ein fehlendes Glied oder eine Umsortierung
   bricht die Kette
5. die Summen der Kette gegen die Kennzahlen im Manifest
6. die Herkunft: Ed25519-Signatur über die kanonische Manifestform und ein
   RFC-3161-Zeitanker über `sha256(utf8(chain_head))`. Beides wird offline
   geprüft; der Zeitanker braucht kein Netz, weil Anfrage, Antwort und
   TSA-Zertifikat im Manifest liegen.
7. die Herkunftsreihe im Manifest (`herkunft_reihe`): `anzahl` gegen die Liste,
   der Gesamtzustand gegen den schlechtesten Einzelzustand und je Eintrag die
   Prüfquote (`ok` + `fehlend` = `gesamt`) sowie die Bedeutung von „ok" (gepinnt,
   gleicher `key_id`, kein fehlender Check). Eine Abweichung ist der eigene
   Befund `herkunft_reihe` — auch dann, wenn die Signatur gültig ist. Belege vor
   Zyklus 16 führen die Reihe nicht; dort steht das im Befund statt als Fehler.

Exit-Codes: 0 = alles stimmt, 1 = Abweichung, 2 = Aufruf-/Lesefehler.

Das Skript liest nur. Es braucht kein laufendes Isaac, keine Datenbank und
keinen Netzzugang — Blatt, Manifest und `openssl` genügen. Ob der signierende
Schlüssel dem richtigen Besitzer gehört, kann nur ein gepinnter `--key-id`
zeigen; ohne Pin belegt die Signatur die Unversehrtheit, nicht die Identität.

Schlüssel sichern und wiederherstellen (ohne Dashboard, ohne Server):

    python evidence_signing.py status
    python evidence_signing.py backup            # zweiter Ort, Hash-Manifest
    python evidence_signing.py verify-backup     # Hashes + Private→Public prüfen
    python evidence_signing.py restore           # byte-gleich zurück in data/

Geht der Schlüssel verloren und es gibt kein Backup, entsteht beim nächsten
Export eine **neue Identität**: alte Belege bleiben mit ihrem alten `key_id`
gültig, aber jeder Pin auf den alten Schlüssel muss bewusst aktualisiert werden.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence_signing import pin_path, read_pin
from monitor_evidence import verify_pair

WANTED = ("task_laeufe", "laeufe_mit_gate", "pruefungen", "verweigert", "erlaubt")


def _default_manifest(md_path: Path) -> Path:
    return md_path.with_suffix(".manifest.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Belegblatt gegen sein Manifest prüfen (offline, ohne Dashboard).")
    parser.add_argument("blatt", help="Pfad zum Belegblatt (.md)")
    parser.add_argument("--manifest", help="Pfad zum Manifest (.json); Standard: <blatt>.manifest.json")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")
    parser.add_argument("--legacy", action="store_true",
                        help="nur Integrität prüfen (Belege vor Zyklus 11, ohne Signatur/Anker)")
    parser.add_argument("--tsa-ca", help="TSA-CA-Zertifikat (PEM) zum Pinnen statt des eingebetteten")
    parser.add_argument("--key-id", help="erwartete Ed25519-Schlüssel-ID (16 Hex) zum Pinnen")
    parser.add_argument("--pin-file", help="Datei mit dem erwarteten key_id "
                                          "(Standard: data/evidence_key_id.pin, falls vorhanden)")
    parser.add_argument("--no-pin", action="store_true",
                        help="Pin-Datei bewusst nicht verwenden (nur Unversehrtheit prüfen)")
    args = parser.parse_args(argv)

    md_path = Path(args.blatt)
    manifest_path = Path(args.manifest) if args.manifest else _default_manifest(md_path)

    if not md_path.is_file():
        print(f"FEHLER  Belegblatt nicht lesbar: {md_path}", file=sys.stderr)
        return 2
    if not manifest_path.is_file():
        print(f"FEHLER  Manifest nicht lesbar: {manifest_path}", file=sys.stderr)
        return 2

    try:
        markdown = md_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"FEHLER  Belegblatt nicht lesbar: {exc}", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FEHLER  Manifest nicht lesbar: {exc}", file=sys.stderr)
        return 2

    pin = args.key_id
    pin_quelle = "--key-id" if pin else ""
    if not pin and not args.no_pin:
        pin = read_pin(args.pin_file)
        if pin:
            pin_quelle = f"Pin {args.pin_file or pin_path()}"

    result = verify_pair(markdown, manifest, pruefe_herkunft=not args.legacy,
                         tsa_ca=args.tsa_ca, pinned_key_id=pin,
                         use_pin=not args.no_pin)

    if args.json:
        print(json.dumps({
            "ok": result["ok"],
            "blatt": str(md_path),
            "manifest": str(manifest_path),
            "sha256": result.get("sha256"),
            "bytes": result.get("bytes"),
            "chain_head": result.get("chain_head"),
            "numbers": result.get("numbers"),
            "checks": result.get("checks"),
            "herkunft": result.get("herkunft"),
            "erwarteter_key_id": pin or None,
        }, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1

    print(f"Blatt     {md_path}")
    print(f"Manifest  {manifest_path}  (Schema {manifest.get('schema') or '—'})")
    print()
    for check in result["checks"]:
        mark = "OK  " if check["ok"] else "FEHL"
        print(f"[{mark}] {check['check']}: {check['detail']}")
    print()

    numbers = result.get("numbers") or {}
    declared = manifest.get("kennzahlen") if isinstance(manifest.get("kennzahlen"), dict) else {}
    print("Kennzahlen im Blatt:  " + " · ".join(f"{k}={numbers.get(k)}" for k in WANTED))
    print("Kennzahlen im Manifest: " + " · ".join(f"{k}={declared.get(k)}" for k in WANTED))
    print(f"Kettenkopf: {result.get('chain_head') or '—'}  ({result.get('rows', 0)} Glieder)")
    print(f"SHA-256:    {result.get('sha256') or '—'}")
    verification = manifest.get("verification")
    if isinstance(verification, dict):
        print(f"Beim Schreiben geprüft: {'ok' if verification.get('ok') else 'FEHLERHAFT'}"
              f" ({verification.get('geprueft_am') or '—'})")

    herkunft = result.get("herkunft")
    if isinstance(herkunft, dict):
        sig = herkunft.get("signatur") or {}
        anker = herkunft.get("zeitanker") or {}
        ident = herkunft.get("identitaet") or {}
        print(f"Herkunft: Signatur {'gültig' if sig.get('ok') else 'UNGEKLÄRT'} · "
              f"Schlüssel {sig.get('key_id') or '—'}"
              f"{' (gepinnt)' if sig.get('gepinnt') else ' (ungepinnt — Identität nicht belegt)'}")
        print(f"          Zeitanker {'gesetzt' if anker.get('ok') else 'FEHLT'} · "
              f"{anker.get('detail') or '—'}")
        if ident.get("gepinnt"):
            if ident.get("wechsel"):
                print(f"!! IDENTITÄT ABWEICHEND  erwartet {ident.get('erwartet')} · "
                      f"gefunden {ident.get('gefunden') or '—'}")
            else:
                print(f"Identität: Schlüssel {ident.get('gefunden')} — erwartet "
                      f"{ident.get('erwartet')} ({pin_quelle or 'Pin'})")
        else:
            print("Identität: ungepinnt — Unversehrtheit belegt, Urheberschaft nicht. "
                  "Pin: --key-id, --pin-file oder data/evidence_key_id.pin")
    elif args.legacy:
        print("Herkunft: nicht geprüft (--legacy) — Signatur und Zeitanker bleiben offen.")

    if result["ok"]:
        tail = ("nur Integrität — Herkunft wurde mit --legacy nicht geprüft."
                if args.legacy else
                "Datei, Manifest, Kettenkopf und Herkunft stimmen überein.")
        print(f"\nERGEBNIS  Beleg unverändert: {tail}")
        return 0

    failed = [c["check"] for c in result["checks"] if not c["ok"]]
    print(f"\nERGEBNIS  Abweichung: {', '.join(failed)}.")
    ident = (result.get("herkunft") or {}).get("identitaet") or {}
    if ident.get("wechsel"):
        print(f"ACHTUNG   Die Signatur stammt von einem anderen Schlüssel als erwartet: "
              f"erwartet {ident.get('erwartet')} · gefunden {ident.get('gefunden')}.")
        print("          Der Beleg ist unversehrt, aber nicht von der gepinnten Identität — "
              "nicht weiterreichen, bevor der Wechsel erklärt ist.")
    else:
        print("Die Datei oder das Manifest wurde verändert — oder beides gehört nicht zusammen.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
