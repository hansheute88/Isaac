"""Herkunftsnachweis für das Beleg-Manifest: Ed25519-Signatur + RFC-3161-Zeitanker.

Warum OpenSSL und keine Python-Bibliothek: im Projekt-venv ist weder
`cryptography` noch `pynacl` installiert. Beides nachzuinstallieren wäre eine
neue Laufzeitabhängigkeit für einen Prüfpfad, der offline funktionieren soll.
Der `openssl`-CLI ist auf Linux, macOS und in Git-Bash vorhanden und kann
Ed25519 (seit 1.1.1) sowie RFC 3161 (`openssl ts`) vollständig.

Was hier entsteht:

1. **Signatur** — ein Ed25519-Schlüsselpaar unter `data/` (gitignored).
   Signiert wird die kanonische JSON-Form des Manifests *ohne* die Felder
   `signatur`, `zeitanker`, `verification`, `herkunft`. Diese Felder sind
   nachträgliche Beigaben (Prüfergebnis, Anker) und dürfen die Signatur nicht
   verändern.
2. **Zeitanker** — ein RFC-3161-TimeStampReq über
   `sha256(utf8(chain_head))`, an eine TSA geschickt. Gespeichert werden
   Anfrage, Antwort und das TSA-CA-Zertifikat, damit die Prüfung ohne Netz
   läuft. `openssl ts -verify` prüft Signatur, Message-Imprint und Antwort.

Grenze, die ausdrücklich im Manifest steht: die Signatur belegt, dass *dieser
Schlüssel* dieses Manifest erzeugt hat. Sie belegt nicht, wem der Schlüssel
gehört. Der TSA-Anker belegt, dass der Kettenkopf zu einem Zeitpunkt existierte
— vorausgesetzt, dem TSA-Zertifikat wird vertraut (`tsa_ca_sha256` pinnen).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SIGNATUR_ALG = "Ed25519"
CANON_FORMAT = ("json(sort_keys,separators=(',',':'),utf8) ohne "
                "signatur/zeitanker/verification/herkunft")
NICHT_SIGNIERT = ("signatur", "zeitanker", "verification", "herkunft")
ANKER_TYP = "RFC3161"
DEFAULT_TSA = "https://freetsa.org/tsr"
DEFAULT_TSA_CA = "https://freetsa.org/files/cacert.pem"
_TSA_TIMEOUT = 12.0
BACKUP_SCHEMA = "isaac-evidence-key-backup/1"
BACKUP_META = "key-backup.json"


# ── OpenSSL-Aufrufe ────────────────────────────────────────────────────────

def openssl_bin() -> str | None:
    return shutil.which("openssl")


def _require_openssl() -> str:
    exe = openssl_bin()
    if not exe:
        raise RuntimeError("openssl nicht gefunden — Signatur/Zeitanker nicht möglich")
    return exe


def _run(args: list[str], workdir: Path, timeout: float = 25.0) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(workdir), capture_output=True, timeout=timeout)


def _last_line(proc: subprocess.CompletedProcess) -> str:
    text = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
    return text[-1] if text else ""


# ── Schlüssel ──────────────────────────────────────────────────────────────

def key_dir() -> Path:
    # Absolut, weil OpenSSL mit einem temporären cwd läuft: ein relativer Pfad
    # würde dort gesucht und nicht im Projektverzeichnis. Ohne Override gilt
    # dieselbe Autorität wie für allen anderen Zustand: `config.DATA_DIR`
    # (folgt `ISAAC_DATA_DIR`) statt eines relativen "data" am cwd.
    override = os.getenv("ISAAC_EVIDENCE_KEY_DIR")
    if override:
        return Path(override).resolve()
    from config import DATA_DIR
    return Path(DATA_DIR).resolve()


def private_key_path() -> Path:
    return key_dir() / "evidence_signing_key.pem"


def public_key_path() -> Path:
    return key_dir() / "evidence_signing_key.pub.pem"


def ensure_keypair() -> tuple[Path, Path]:
    """Erzeugt das Schlüsselpaar beim ersten Export; ein vorhandenes bleibt."""
    priv, pub = private_key_path(), public_key_path()
    if priv.is_file() and pub.is_file():
        return priv, pub
    exe = _require_openssl()
    key_dir().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="isaac_key_") as tmp:
        work = Path(tmp)
        gen = _run([exe, "genpkey", "-algorithm", "ED25519", "-out", "priv.pem"], work)
        if gen.returncode != 0:
            raise RuntimeError(f"Schlüsselerzeugung fehlgeschlagen: {_last_line(gen)}")
        der = _run([exe, "pkey", "-in", "priv.pem", "-pubout"], work)
        if der.returncode != 0:
            raise RuntimeError(f"Public-Key-Ableitung fehlgeschlagen: {_last_line(der)}")
        priv.write_bytes((work / "priv.pem").read_bytes())
        pub.write_bytes(der.stdout)
    try:
        os.chmod(priv, 0o600)
    except OSError:
        pass
    return priv, pub


def public_key_der(pub_path: Path) -> bytes:
    exe = _require_openssl()
    with tempfile.TemporaryDirectory(prefix="isaac_pub_") as tmp:
        proc = _run([exe, "pkey", "-pubin", "-in", str(Path(pub_path).resolve()),
                     "-outform", "DER"], Path(tmp))
    if proc.returncode != 0:
        raise RuntimeError(f"Public-Key nicht lesbar: {_last_line(proc)}")
    return proc.stdout


def key_fingerprint(der: bytes) -> str:
    return hashlib.sha256(der).hexdigest()[:16]


# ── Sicherung, Wiederherstellung und Pin (Zyklus 12) ────────────────────────
# Ein Schlüssel, der nur in `data/` liegt, ist ein Single Point of Failure:
# Laufwerksverlust, ein versehentliches `rm`, ein neuer Rechner — und jede
# künftige Belegkopie trägt eine andere Identität, ohne dass es jemand merkt.
# Deshalb liegt eine byte-gleiche Kopie außerhalb des Repos, mit eigenem
# Manifest (Hash je Datei), und der erwartete `key_id` steht als Pin neben dem
# Schlüssel. Der Pin wird beim ersten Signieren gesetzt (Trust on First Use)
# und nie still überschrieben: ein Wechsel ist eine Entscheidung, kein Nebeneffekt.

def backup_dir() -> Path:
    override = os.getenv("ISAAC_EVIDENCE_BACKUP_DIR")
    return (Path(override) if override else Path.home() / ".isaac" / "evidence-backup").resolve()


def pin_path() -> Path:
    override = os.getenv("ISAAC_EVIDENCE_PIN")
    return (Path(override) if override else key_dir() / "evidence_key_id.pin").resolve()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Schreibt über eine temporäre Datei — kein halbes Schlüsselpaar bei Abbruch."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def key_identity(priv: Path | None = None, pub: Path | None = None) -> dict:
    """Identität des Arbeitsschlüssels: `key_id` und Hash je Datei."""
    priv = Path(priv) if priv else private_key_path()
    pub = Path(pub) if pub else public_key_path()
    if not priv.is_file() or not pub.is_file():
        raise FileNotFoundError(f"Schlüsselpaar unvollständig: {priv} / {pub}")
    pub_bytes, priv_bytes = pub.read_bytes(), priv.read_bytes()
    return {
        "key_id": key_fingerprint(public_key_der(pub)),
        "public_sha256": _sha256_bytes(pub_bytes),
        "private_sha256": _sha256_bytes(priv_bytes),
        "private": str(priv), "public": str(pub),
        "private_bytes": len(priv_bytes), "public_bytes": len(pub_bytes),
    }


def read_pin(path: str | Path | None = None) -> str | None:
    """Der hinterlegte erwartete `key_id` — oder `None`, wenn keiner gesetzt ist."""
    target = Path(path) if path else pin_path()
    try:
        text = target.read_text(encoding="utf-8").strip().lower()
    except OSError:
        return None
    return text or None


def write_pin(key_id: str | None = None, path: str | Path | None = None) -> str:
    """Setzt den erwarteten `key_id` ausdrücklich (Rotation ist eine Entscheidung)."""
    kid = (key_id or key_identity()["key_id"]).strip().lower()
    if len(kid) != 16 or any(c not in "0123456789abcdef" for c in kid):
        raise ValueError(f"key_id muss 16 Hex-Zeichen haben: {kid!r}")
    target = Path(path) if path else pin_path()
    _atomic_write(target, (kid + "\n").encode("utf-8"), 0o600)
    return kid


def _ensure_pin(kid: str) -> None:
    """Erster Pin beim Signieren; ein vorhandener bleibt unangetastet."""
    if read_pin():
        return
    try:
        write_pin(kid)
    except OSError:
        pass


def pruefe_ableitung(priv: Path, pub: Path) -> str:
    """Beweist, dass `pub` aus `priv` stammt — der Public Key allein sagt das nicht."""
    exe = _require_openssl()
    with tempfile.TemporaryDirectory(prefix="isaac_keycheck_") as tmp:
        work = Path(tmp)
        shutil.copyfile(priv, work / "priv.pem")
        proc = _run([exe, "pkey", "-in", "priv.pem", "-pubout", "-outform", "DER",
                     "-out", "der.bin"], work)
        if proc.returncode != 0:
            raise RuntimeError(f"Private Key nicht lesbar: {_last_line(proc)}")
        derived = (work / "der.bin").read_bytes()
    if _sha256_bytes(derived) != _sha256_bytes(public_key_der(pub)):
        raise RuntimeError("Public Key passt nicht zum Private Key — das Backup ist kein Paar")
    return key_fingerprint(derived)


def verify_backup(dest: str | Path | None = None) -> dict:
    """Liest das Backup-Manifest und prüft jede Datei gegen ihren Hash."""
    target = Path(dest).expanduser().resolve() if dest else backup_dir()
    meta_path = target / BACKUP_META
    if not meta_path.is_file():
        raise FileNotFoundError(f"Kein Backup-Manifest: {meta_path}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Backup-Manifest unlesbar: {exc}") from exc
    dateien = meta.get("dateien") if isinstance(meta.get("dateien"), dict) else {}
    if not dateien:
        raise RuntimeError("Backup-Manifest nennt keine Dateien")
    for name, info in dateien.items():
        path = target / name
        if not path.is_file():
            raise FileNotFoundError(f"Backup unvollständig: {name} fehlt in {target}")
        if _sha256_bytes(path.read_bytes()) != str((info or {}).get("sha256") or ""):
            raise RuntimeError(f"Backup beschädigt: {name} hat nicht den Hash aus dem Manifest")
    priv, pub = target / private_key_path().name, target / public_key_path().name
    if not priv.is_file() or not pub.is_file():
        raise FileNotFoundError(f"Backup enthält kein Schlüsselpaar in {target}")
    kid = pruefe_ableitung(priv, pub)
    if kid != str(meta.get("key_id") or ""):
        raise RuntimeError(
            f"Backup-Identität weicht ab: Manifest {meta.get('key_id')} · Schlüssel {kid}")
    return {"pfad": str(target), "key_id": kid, "meta": meta, "dateien": sorted(dateien)}


def backup_key(dest: str | Path | None = None, note: str = "") -> dict:
    """Schreibt eine byte-gleiche Kopie des Arbeitsschlüssels an einen zweiten Ort."""
    priv, pub = ensure_keypair()
    ident = key_identity(priv, pub)
    target = Path(dest).expanduser().resolve() if dest else backup_dir()
    if target == key_dir().resolve():
        raise ValueError("Backup-Ziel ist das Schlüsselverzeichnis — das ist keine zweite Ablage")
    priv_bytes, pub_bytes = priv.read_bytes(), pub.read_bytes()
    _atomic_write(target / priv.name, priv_bytes, 0o600)
    _atomic_write(target / pub.name, pub_bytes, 0o644)
    meta = {
        "schema": BACKUP_SCHEMA,
        "key_id": ident["key_id"],
        "erstellt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "quelle": str(priv),
        "notiz": note,
        "dateien": {
            priv.name: {"sha256": _sha256_bytes(priv_bytes), "bytes": len(priv_bytes),
                        "rolle": "private"},
            pub.name: {"sha256": _sha256_bytes(pub_bytes), "bytes": len(pub_bytes),
                       "rolle": "public"},
        },
    }
    _atomic_write(target / BACKUP_META,
                  json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"), 0o600)
    check = verify_backup(target)          # zurücklesen und die Hashes prüfen
    if check["key_id"] != ident["key_id"]:
        raise RuntimeError("Backup reproduziert eine andere Identität")
    return {**check, "priv": str(target / priv.name), "pub": str(target / pub.name)}


def restore_key(src: str | Path | None = None, erwartet: str | None = None,
                pin: bool = True) -> dict:
    """Stellt den Arbeitsschlüssel aus dem Backup wieder her — byte-gleich."""
    source = Path(src).expanduser().resolve() if src else backup_dir()
    check = verify_backup(source)
    kid = check["key_id"]
    if erwartet and erwartet.strip().lower() != kid:
        raise RuntimeError(f"Backup-Identität weicht ab: erwartet {erwartet} · gefunden {kid}")
    priv_name, pub_name = private_key_path().name, public_key_path().name
    priv_bytes = (source / priv_name).read_bytes()
    pub_bytes = (source / pub_name).read_bytes()
    vorher = key_identity() if private_key_path().is_file() and public_key_path().is_file() else None
    key_dir().mkdir(parents=True, exist_ok=True)
    _atomic_write(private_key_path(), priv_bytes, 0o600)
    _atomic_write(public_key_path(), pub_bytes, 0o644)
    nachher = key_identity()
    if nachher["key_id"] != kid:
        raise RuntimeError(f"Restore ergab eine andere Identität: {nachher['key_id']} statt {kid}")
    if (nachher["private_sha256"] != _sha256_bytes(priv_bytes)
            or nachher["public_sha256"] != _sha256_bytes(pub_bytes)):
        raise RuntimeError("Restore ist nicht byte-gleich zum Backup")
    pin_vorher = read_pin()
    pin_stand = "unverändert"
    if pin:
        if not pin_vorher:
            write_pin(kid)
            pin_stand = "gesetzt"
        elif pin_vorher != kid:
            pin_stand = f"abweichend: Pin {pin_vorher} · Schlüssel {kid} (nicht überschrieben)"
    return {"key_id": nachher["key_id"], "byte_gleich": True,
            "wechsel": bool(vorher and vorher["key_id"] != nachher["key_id"]),
            "vorher": vorher["key_id"] if vorher else None,
            "pin": pin_stand, "quelle": str(source), "priv": nachher["private"]}


# ── Signatur ───────────────────────────────────────────────────────────────

def canonical_bytes(manifest: dict) -> bytes:
    """Die signierte Form: alles außer den nachträglichen Beigaben."""
    body = {k: v for k, v in (manifest or {}).items() if k not in NICHT_SIGNIERT}
    return json.dumps(body, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sign_manifest(manifest: dict, priv: Path | None = None, pub: Path | None = None) -> dict:
    """Gibt eine Kopie mit `signatur` zurück; das Original bleibt unverändert."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest muss ein Objekt sein")
    exe = _require_openssl()
    if priv is None or pub is None:
        priv, pub = ensure_keypair()
    der = public_key_der(pub)
    payload = canonical_bytes(manifest)
    with tempfile.TemporaryDirectory(prefix="isaac_sign_") as tmp:
        work = Path(tmp)
        (work / "payload.bin").write_bytes(payload)
        proc = _run([exe, "pkeyutl", "-sign", "-rawin", "-inkey", str(Path(priv).resolve()),
                     "-in", "payload.bin", "-out", "sig.bin"], work)
        if proc.returncode != 0:
            raise RuntimeError(f"Signieren fehlgeschlagen: {_last_line(proc)}")
        sig = (work / "sig.bin").read_bytes()
    kid = key_fingerprint(der)
    _ensure_pin(kid)                       # TOFU: erster Pin, nie überschrieben
    signed = dict(manifest)
    signed["signatur"] = {
        "alg": SIGNATUR_ALG,
        "key_id": kid,
        "public_key_der_b64": base64.b64encode(der).decode("ascii"),
        "sig_b64": base64.b64encode(sig).decode("ascii"),
        "ueber": CANON_FORMAT,
        "erstellt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return signed


def verify_signature(manifest: dict, pinned_key_id: str | None = None) -> dict:
    """Prüft die Signatur gegen den eingebetteten (oder gepinnten) Schlüssel.

    `gepinnt` sagt, ob ein erwarteter `key_id` vorlag. Weicht er ab, nennen
    `erwartet` und `gefunden` beide Werte — der Aufrufer darf daraus keinen
    stillen Erfolg machen.
    """
    pin = str(pinned_key_id).strip().lower() if pinned_key_id else ""
    base = {"erwartet": pin or None, "gefunden": None, "gepinnt": bool(pin),
            "wechsel": False}
    sig = manifest.get("signatur") if isinstance(manifest, dict) else None
    if not isinstance(sig, dict):
        return {**base, "ok": False,
                "detail": "keine Signatur im Manifest — Herkunft nicht belegt", "key_id": None}
    if sig.get("alg") != SIGNATUR_ALG:
        return {**base, "ok": False, "detail": f"unbekanntes Verfahren: {sig.get('alg')!r}",
                "key_id": sig.get("key_id")}
    try:
        der = base64.b64decode(str(sig.get("public_key_der_b64") or ""), validate=True)
        raw_sig = base64.b64decode(str(sig.get("sig_b64") or ""), validate=True)
    except Exception:
        return {**base, "ok": False, "detail": "Signaturfeld ist kein gültiges Base64",
                "key_id": sig.get("key_id")}
    kid = key_fingerprint(der) if der else ""
    if kid != str(sig.get("key_id") or ""):
        return {**base, "ok": False, "gefunden": kid,
                "detail": (f"key_id im Manifest ({sig.get('key_id') or '—'}) passt nicht "
                           f"zum Schlüssel ({kid or '—'})"),
                "key_id": kid}
    if pin and pin != kid:
        return {**base, "ok": False, "gefunden": kid, "wechsel": True,
                "detail": f"Signatur-Identität weicht ab: erwartet {pin} · gefunden {kid}",
                "key_id": kid}
    exe = openssl_bin()
    if not exe:
        return {**base, "ok": False, "detail": "openssl fehlt — Signatur nicht prüfbar",
                "key_id": kid, "gefunden": kid}
    payload = canonical_bytes(manifest)
    with tempfile.TemporaryDirectory(prefix="isaac_verify_") as tmp:
        work = Path(tmp)
        (work / "pub.der").write_bytes(der)
        (work / "payload.bin").write_bytes(payload)
        (work / "sig.bin").write_bytes(raw_sig)
        pub = _run([exe, "pkey", "-pubin", "-inform", "DER", "-in", "pub.der", "-out", "pub.pem"], work)
        if pub.returncode != 0:
            return {"ok": False, "detail": f"Schlüssel nicht lesbar: {_last_line(pub)}",
                    "key_id": kid, "gepinnt": bool(pinned_key_id)}
        proc = _run([exe, "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", "pub.pem",
                     "-in", "payload.bin", "-sigfile", "sig.bin"], work)
    if proc.returncode == 0:
        detail = f"Ed25519 gültig · Schlüssel {kid}" + (" (gepinnt)" if pin else "")
        return {**base, "ok": True, "detail": detail, "key_id": kid, "gefunden": kid}
    return {**base, "ok": False, "gefunden": kid,
            "detail": f"Signatur ungültig: {_last_line(proc) or 'Verifikation fehlgeschlagen'}",
            "key_id": kid}


# ── RFC 3161 ───────────────────────────────────────────────────────────────

def imprint_of(chain_head: str) -> str:
    return "sha256:" + hashlib.sha256(str(chain_head or "").encode("utf-8")).hexdigest()


def _tsa_ca_pem(url: str | None, timeout: float = _TSA_TIMEOUT) -> tuple[str, str]:
    """Liefert (PEM, Quelle). Quelle: Datei, Netz oder leer."""
    override = os.getenv("ISAAC_EVIDENCE_TSA_CA")
    if override:
        path = Path(override)
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace"), f"datei:{path}"
        if override.startswith("http"):
            url = override
    cache = key_dir() / "evidence_tsa_ca.pem"
    if cache.is_file():
        return cache.read_text(encoding="utf-8", errors="replace"), f"cache:{cache}"
    url = url or DEFAULT_TSA_CA
    if not url:
        return "", ""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            pem = resp.read().decode("utf-8", "replace")
    except Exception:
        return "", ""
    if "BEGIN CERTIFICATE" not in pem:
        return "", ""
    try:
        key_dir().mkdir(parents=True, exist_ok=True)
        cache.write_text(pem, encoding="utf-8")
    except OSError:
        pass
    return pem, f"netz:{url}"


def _reply_fields(exe: str, work: Path, resp_name: str) -> dict:
    proc = _run([exe, "ts", "-reply", "-in", resp_name, "-text"], work)
    text = proc.stdout.decode("utf-8", "replace")
    fields = {"granted": "Status: Granted" in text, "text": text}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Time stamp:"):
            fields["gen_time"] = line.split(":", 1)[1].strip()
        elif line.startswith("Serial number:"):
            fields["serial"] = line.split(":", 1)[1].strip()
    return fields


def _ts_verify(exe: str, work: Path, resp_name: str, req_name: str, ca_name: str) -> tuple[bool, str]:
    proc = _run([exe, "ts", "-verify", "-in", resp_name, "-queryfile", req_name,
                 "-CAfile", ca_name], work)
    out = (proc.stdout or b"").decode("utf-8", "replace")
    err = (proc.stderr or b"").decode("utf-8", "replace")
    ok = proc.returncode == 0 and "Verification: OK" in out
    reason = ""
    for line in (err + "\n" + out).splitlines():
        if "error:" in line.lower() or "Verification: FAILED" in line:
            reason = line.strip()
            break
    return ok, reason


def anchor_from_reply(chain_head: str, request: bytes, response: bytes,
                      tsa: str, ca_pem: str = "", ca_quelle: str = "") -> dict:
    """Baut den `zeitanker`-Block aus einer bereits erhaltenen TSA-Antwort."""
    exe = openssl_bin()
    base = {
        "typ": ANKER_TYP,
        "tsa": tsa,
        "imprint": imprint_of(chain_head),
        "anfrage_b64": base64.b64encode(request).decode("ascii"),
        "antwort_b64": base64.b64encode(response).decode("ascii"),
        "tsa_ca_pem": ca_pem,
        "tsa_ca_quelle": ca_quelle,
        "tsa_ca_sha256": (hashlib.sha256(ca_pem.encode("utf-8")).hexdigest()[:16] if ca_pem else None),
        "geprueft_am": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if not exe:
        return {**base, "status": "fehlgeschlagen", "fehler": "openssl fehlt"}
    with tempfile.TemporaryDirectory(prefix="isaac_tsa_") as tmp:
        work = Path(tmp)
        (work / "req.tsq").write_bytes(request)
        (work / "resp.tsr").write_bytes(response)
        fields = _reply_fields(exe, work, "resp.tsr")
        if not fields["granted"]:
            first = next((ln.strip() for ln in fields["text"].splitlines()
                          if ln.strip().startswith("Status:")), "Antwort nicht lesbar")
            return {**base, "status": "fehlgeschlagen", "fehler": f"TSA verweigerte: {first}"}
        ca_name = ""
        if ca_pem:
            (work / "ca.pem").write_text(ca_pem, encoding="utf-8")
            ca_name = "ca.pem"
        else:
            # Ohne CA bleibt nur die im Token eingebettete Kette — selbstkonsistent,
            # aber kein unabhängiger Vertrauensanker.
            _run([exe, "ts", "-reply", "-in", "resp.tsr", "-token_out", "-out", "token.der"], work)
            proc = _run([exe, "pkcs7", "-inform", "DER", "-in", "token.der",
                         "-print_certs", "-out", "token_ca.pem"], work)
            if proc.returncode == 0 and (work / "token_ca.pem").is_file():
                ca_name = "token_ca.pem"
                base["tsa_ca_pem"] = (work / "token_ca.pem").read_text(encoding="utf-8", errors="replace")
                base["tsa_ca_quelle"] = "token (nicht unabhängig geprüft)"
        if not ca_name:
            return {**base, "status": "fehlgeschlagen", "fehler": "kein TSA-Zertifikat verfügbar"}
        ok, reason = _ts_verify(exe, work, "resp.tsr", "req.tsq", ca_name)
        if not ok:
            return {**base, "status": "fehlgeschlagen",
                    "fehler": f"TSA-Signatur nicht bestätigt: {reason or 'unbekannt'}"}
    return {**base, "status": "ok", "gen_time": fields.get("gen_time"),
            "serial": fields.get("serial"), "fehler": None}


def anchor_chain_head(chain_head: str, tsa_url: str | None = None,
                      timeout: float = _TSA_TIMEOUT) -> dict:
    """Holt einen echten RFC-3161-Zeitstempel für den Kettenkopf.

    Gibt bei jedem Fehler einen `status: "fehlgeschlagen"`-Block mit Grund
    zurück — der Export schreibt dann trotzdem, aber ohne Zeitanker.
    """
    url = tsa_url or os.getenv("ISAAC_EVIDENCE_TSA_URL") or DEFAULT_TSA
    exe = openssl_bin()
    if not exe:
        return {"typ": ANKER_TYP, "tsa": url, "status": "fehlgeschlagen",
                "imprint": imprint_of(chain_head), "fehler": "openssl fehlt"}
    with tempfile.TemporaryDirectory(prefix="isaac_tsa_req_") as tmp:
        work = Path(tmp)
        # Inhalt der Datei = Kettenkopf; der Imprint ist damit
        # sha256(utf8(chain_head)) und offline nachrechenbar.
        (work / "head.txt").write_text(str(chain_head or ""), encoding="utf-8")
        proc = _run([exe, "ts", "-query", "-data", "head.txt", "-sha256", "-cert",
                     "-out", "req.tsq"], work)
        if proc.returncode != 0:
            return {"typ": ANKER_TYP, "tsa": url, "status": "fehlgeschlagen",
                    "imprint": imprint_of(chain_head),
                    "fehler": f"Anfrage nicht erzeugbar: {_last_line(proc)}"}
        request = (work / "req.tsq").read_bytes()
    http = urllib.request.Request(
        url, data=request,
        headers={"Content-Type": "application/timestamp-query",
                 "Accept": "application/timestamp-reply",
                 "User-Agent": "isaac-evidence/1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(http, timeout=timeout) as resp:
            response = resp.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"typ": ANKER_TYP, "tsa": url, "status": "fehlgeschlagen",
                "imprint": imprint_of(chain_head), "anfrage_b64": base64.b64encode(request).decode("ascii"),
                "fehler": f"TSA nicht erreichbar: {type(exc).__name__}: {exc}"}
    ca_pem, ca_quelle = _tsa_ca_pem(None, timeout=timeout)
    return anchor_from_reply(chain_head, request, response, url, ca_pem, ca_quelle)


def verify_anchor(zeitanker: dict, chain_head: str, ca_file: str | None = None) -> dict:
    """Prüft die gespeicherte TSA-Antwort offline gegen den Kettenkopf."""
    if not isinstance(zeitanker, dict):
        return {"ok": False, "detail": "kein Zeitanker im Manifest", "gen_time": None, "tsa": None}
    if zeitanker.get("status") != "ok":
        return {"ok": False, "detail": "Zeitanker wurde nicht gesetzt: "
                + str(zeitanker.get("fehler") or "ohne Grund"),
                "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
    expect = imprint_of(chain_head)
    if str(zeitanker.get("imprint") or "") != expect:
        return {"ok": False, "detail": f"Imprint passt nicht zum Kettenkopf (erwartet {expect[:19]}…)",
                "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
    exe = openssl_bin()
    if not exe:
        return {"ok": False, "detail": "openssl fehlt — Zeitanker nicht prüfbar",
                "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
    try:
        request = base64.b64decode(str(zeitanker.get("anfrage_b64") or ""), validate=True)
        response = base64.b64decode(str(zeitanker.get("antwort_b64") or ""), validate=True)
    except Exception:
        return {"ok": False, "detail": "Anfrage/Antwort sind kein gültiges Base64",
                "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
    with tempfile.TemporaryDirectory(prefix="isaac_tsa_verify_") as tmp:
        work = Path(tmp)
        (work / "req.tsq").write_bytes(request)
        (work / "resp.tsr").write_bytes(response)
        ca_pem = ""
        quelle = ""
        if ca_file:
            path = Path(ca_file)
            if path.is_file():
                ca_pem, quelle = path.read_text(encoding="utf-8", errors="replace"), f"datei:{path}"
        if not ca_pem:
            ca_pem = str(zeitanker.get("tsa_ca_pem") or "")
            quelle = str(zeitanker.get("tsa_ca_quelle") or "manifest")
        if not ca_pem:
            return {"ok": False, "detail": "kein TSA-Zertifikat zum Prüfen",
                    "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
        (work / "ca.pem").write_text(ca_pem, encoding="utf-8")
        ok, reason = _ts_verify(exe, work, "resp.tsr", "req.tsq", "ca.pem")
        if not ok:
            return {"ok": False, "detail": f"TSA-Signatur nicht bestätigt: {reason or 'unbekannt'}",
                    "gen_time": zeitanker.get("gen_time"), "tsa": zeitanker.get("tsa")}
        fields = _reply_fields(exe, work, "resp.tsr")
    gen_time = fields.get("gen_time") or zeitanker.get("gen_time")
    stored = zeitanker.get("gen_time")
    if stored and gen_time and stored != gen_time:
        # Die gespeicherte Zeit steht nicht in der Signatur. Weicht sie vom
        # Token ab, ist der Block manipuliert — dann kein grünes Licht.
        return {"ok": False,
                "detail": f"gespeicherte Zeit {stored} ≠ Token {gen_time}",
                "gen_time": gen_time, "tsa": zeitanker.get("tsa")}
    detail = f"{gen_time} · {zeitanker.get('tsa')} · CA {quelle}"
    return {"ok": True, "detail": detail, "gen_time": gen_time, "tsa": zeitanker.get("tsa"),
            "serial": fields.get("serial") or zeitanker.get("serial")}


# ── Kommandozeile (Zyklus 12) ───────────────────────────────────────────────
# Die Prozedur muss ohne Dashboard laufen: ein Backup, das nur eine UI kann,
# hilft genau dann nicht, wenn der Rechner mit der UI weg ist.

def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Ed25519-Signaturschlüssel verwalten: Status, Backup, Restore, Pin.")
    sub = parser.add_subparsers(dest="kommando")
    sub.add_parser("status", help="Arbeitsschlüssel, Pin und Backup zeigen")

    p_bak = sub.add_parser("backup", help="byte-gleiche Kopie an einen zweiten Ort schreiben")
    p_bak.add_argument("--to", help="Zielverzeichnis (Standard: ~/.isaac/evidence-backup "
                                     "oder ISAAC_EVIDENCE_BACKUP_DIR)")
    p_bak.add_argument("--note", default="", help="Notiz im Backup-Manifest")

    p_res = sub.add_parser("restore", help="Arbeitsschlüssel aus dem Backup wiederherstellen")
    p_res.add_argument("--from", dest="quelle", help="Quellverzeichnis")
    p_res.add_argument("--erwartet", help="erwartete key_id; Abweichung bricht ab")
    p_res.add_argument("--kein-pin", action="store_true", help="Pin-Datei nicht anfassen")

    p_ver = sub.add_parser("verify-backup", help="Backup-Manifest und Hashes prüfen (ohne Schreiben)")
    p_ver.add_argument("--from", dest="quelle", help="Quellverzeichnis")

    p_pin = sub.add_parser("pin", help="erwarteten key_id setzen oder zeigen")
    p_pin.add_argument("--key-id", help="neuer erwarteter key_id (16 Hex); Standard: aktueller Schlüssel")
    p_pin.add_argument("--clear", action="store_true", help="Pin-Datei entfernen")

    args = parser.parse_args(argv)
    cmd = args.kommando or "status"
    try:
        if cmd == "status":
            try:
                ident = key_identity()
            except (FileNotFoundError, RuntimeError) as exc:
                print(f"Arbeitsschlüssel  keiner — {exc}")
                ident = None
            if ident:
                print(f"Arbeitsschlüssel  {ident['key_id']}")
                print(f"Privat            {ident['private']} ({ident['private_bytes']} B, "
                      f"sha256 {ident['private_sha256'][:16]}…)")
                print(f"Öffentlich        {ident['public']} ({ident['public_bytes']} B, "
                      f"sha256 {ident['public_sha256'][:16]}…)")
            print(f"Pin               {read_pin() or '—'}  ({pin_path()})")
            try:
                check = verify_backup()
                print(f"Backup            {check['pfad']} · key_id {check['key_id']} · "
                      f"{len(check['dateien'])} Dateien, Hashes ok")
            except (OSError, RuntimeError) as exc:
                print(f"Backup            FEHLT/UNGÜLTIG — {exc}")
                print("                  Sichern: python evidence_signing.py backup")
            return 0

        if cmd == "backup":
            info = backup_key(getattr(args, "to", None), getattr(args, "note", "") or "")
            print(f"Backup            {info['priv']}")
            print(f"                  {info['pub']}")
            print(f"Identität         {info['key_id']} (byte-gleich, Hash im Manifest geprüft)")
            if str(Path(info["pfad"]).resolve()).startswith(str(key_dir().resolve())):
                print("WARNUNG           Backup liegt im Schlüsselverzeichnis — keine zweite Ablage.")
            return 0

        if cmd == "restore":
            info = restore_key(getattr(args, "quelle", None), getattr(args, "erwartet", None),
                               pin=not getattr(args, "kein_pin", False))
            print(f"Restore           {info['quelle']} → {info['priv']}")
            print(f"Identität         {info['key_id']} (byte-gleich zum Backup)")
            print(f"Wechsel           {'ja, vorher ' + str(info['vorher']) if info['wechsel'] else 'nein'}")
            print(f"Pin               {info['pin']}")
            return 0

        if cmd == "verify-backup":
            info = verify_backup(getattr(args, "quelle", None))
            print(f"Backup            {info['pfad']}")
            print(f"Identität         {info['key_id']} · Dateien {', '.join(info['dateien'])}")
            print("ERGEBNIS          Manifest und Hashes stimmen; Public Key stammt aus dem Private Key.")
            return 0

        if cmd == "pin":
            if getattr(args, "clear", False):
                try:
                    pin_path().unlink()
                except OSError:
                    pass
                print(f"Pin               entfernt ({pin_path()})")
                return 0
            kid = write_pin(getattr(args, "key_id", None))
            print(f"Pin               {kid}  ({pin_path()})")
            return 0

        parser.print_help()
        return 2
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FEHLER            {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
