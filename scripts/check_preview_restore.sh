#!/usr/bin/env sh
# Restore-Test für den Preview-Pfad — belegt, dass ein frisch aufgebautes .venv
# die Validierung trägt, statt sich auf ein zufällig noch vorhandenes venv zu verlassen.
#
#   sh scripts/check_preview_restore.sh
#   ISAAC_RESTORE_KEEP_BACKUP=1 sh scripts/check_preview_restore.sh
#   ISAAC_RESTORE_KERNEL_ONLY=1 sh scripts/check_preview_restore.sh    # Gegenprobe
#
# Ablauf (Default):
#   1. .venv -> .venv.restore-backup wegschieben (ein altes Backup wird vorher gelöscht).
#   2. Frisches .venv, dann pip install -r requirements-free.txt und
#      -r requirements-validation.txt.
#   3. sanity_check.py in genau diesem venv.
#   Jeder Schritt druckt seinen Exit-Code. Exit 0 nur, wenn alle grün sind; bei einem
#   Fehlschlag wird das alte .venv zurückgeschoben (Rollback), damit der Startpfad
#   nicht ohne venv zurückbleibt.
#
# Gegenprobe (ISAAC_RESTORE_KERNEL_ONLY=1): baut ein Wegwerf-venv .venv.kernel-probe
# nur aus requirements-free.txt und erwartet, dass sanity_check.py dort scheitert.
# Das belegt, dass Flask/jsonschema wirklich Validierungs-Abhängigkeiten sind.
# .venv bleibt dabei unangetastet.
set -u

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT" || exit 1

KERNEL_REQ=requirements-free.txt
VALIDATION_REQ=requirements-validation.txt
VENV=.venv
BACKUP=.venv.restore-backup
PROBE_VENV=.venv.kernel-probe

say() { printf '[restore] %s\n' "$*"; }

for f in "$KERNEL_REQ" sanity_check.py; do
  if [ ! -f "$f" ]; then
    say "FEHLER: $f fehlt (Arbeitsverzeichnis $ROOT?)"
    exit 1
  fi
done

# ---------------------------------------------------------------------------
# Gegenprobe: nur Kernel-Pflichtliste, Validierung bewusst weggelassen
# ---------------------------------------------------------------------------
if [ "${ISAAC_RESTORE_KERNEL_ONLY:-0}" = "1" ]; then
  say "Gegenprobe: Wegwerf-venv nur aus $KERNEL_REQ (ohne $VALIDATION_REQ)"
  rm -rf "$PROBE_VENV"
  python3 -m venv "$PROBE_VENV"
  RC=$?
  say "venv anlegen: Exit $RC"
  if [ "$RC" -ne 0 ] || [ ! -x "$PROBE_VENV/bin/python" ]; then
    say "ERGEBNIS: PROBE_FEHLER (venv ließ sich nicht anlegen)"
    exit 1
  fi

  "$PROBE_VENV/bin/python" -m pip install --quiet -r "$KERNEL_REQ"
  RC=$?
  say "pip install -r $KERNEL_REQ: Exit $RC"
  if [ "$RC" -ne 0 ]; then
    rm -rf "$PROBE_VENV"
    say "ERGEBNIS: PROBE_FEHLER (Installation scheiterte)"
    exit 1
  fi

  "$PROBE_VENV/bin/python" sanity_check.py >"$PROBE_VENV/sanity.log" 2>&1
  RC=$?
  say "sanity_check.py ohne Validierungs-Pakete: Exit $RC (erwartet: != 0)"
  if [ "$RC" -eq 0 ]; then
    say "  unerwartet grün – Flask/jsonschema kamen von woanders ins venv:"
    grep -m3 '\[OK\] import \(monitor_api\|tool_runtime\)' "$PROBE_VENV/sanity.log"
    rm -rf "$PROBE_VENV"
    say "ERGEBNIS: PROBE_UNERWARTET_GRUEN"
    exit 1
  fi
  say "  erste Fehlerzeilen:"
  grep -m3 '\[FAIL\]' "$PROBE_VENV/sanity.log"
  rm -rf "$PROBE_VENV"
  say "ERGEBNIS: PROBE_OK (ohne $VALIDATION_REQ scheitert die Validierung)"
  exit 0
fi

# ---------------------------------------------------------------------------
# Restore: altes venv wegsichern
# ---------------------------------------------------------------------------
say "1) venv wegsichern: $VENV -> $BACKUP"
if [ -e "$BACKUP" ]; then
  rm -rf "$BACKUP"
  RC=$?
  say "  altes Backup entfernt: Exit $RC"
  if [ "$RC" -ne 0 ]; then
    say "ERGEBNIS: RESTORE_FEHLER (Backup ließ sich nicht entfernen)"
    exit 1
  fi
fi
if [ -e "$VENV" ]; then
  mv "$VENV" "$BACKUP"
  RC=$?
  say "  wegsichern: Exit $RC"
  if [ "$RC" -ne 0 ]; then
    say "ERGEBNIS: RESTORE_FEHLER (venv ließ sich nicht wegsichern)"
    exit 1
  fi
else
  say "  kein $VENV vorhanden – nichts zu sichern"
fi

rollback() {
  if [ -e "$BACKUP" ]; then
    rm -rf "$VENV"
    mv "$BACKUP" "$VENV"
    say "Rollback: altes $VENV zurückgeschoben"
  fi
}

# ---------------------------------------------------------------------------
# Frisches venv aus den Requirements
# ---------------------------------------------------------------------------
say "2) frisches $VENV anlegen"
python3 -m venv "$VENV"
RC=$?
say "  python3 -m venv: Exit $RC"
if [ "$RC" -ne 0 ] || [ ! -x "$VENV/bin/python" ]; then
  rollback
  say "ERGEBNIS: RESTORE_FEHLER"
  exit 1
fi

say "3) Kernel-Pflicht: pip install -r $KERNEL_REQ"
"$VENV/bin/python" -m pip install --quiet -r "$KERNEL_REQ"
RC=$?
say "  Exit $RC"
if [ "$RC" -ne 0 ]; then
  rollback
  say "ERGEBNIS: RESTORE_FEHLER"
  exit 1
fi

if [ ! -f "$VALIDATION_REQ" ]; then
  say "FEHLER: $VALIDATION_REQ fehlt – sanity_check.py braucht Flask/jsonschema"
  rollback
  say "ERGEBNIS: RESTORE_FEHLER"
  exit 1
fi

say "4) Validierung: pip install -r $VALIDATION_REQ"
"$VENV/bin/python" -m pip install --quiet -r "$VALIDATION_REQ"
RC=$?
say "  Exit $RC"
if [ "$RC" -ne 0 ]; then
  rollback
  say "ERGEBNIS: RESTORE_FEHLER"
  exit 1
fi

say "5) Versionen im frischen venv"
"$VENV/bin/python" - <<'PY'
import importlib.metadata as md

for name in ("aiohttp", "websockets", "python-dotenv", "Flask", "jsonschema"):
    try:
        print(f"  {name}=={md.version(name)}")
    except md.PackageNotFoundError:
        print(f"  {name}: FEHLT")
PY

say "6) Validierung: sanity_check.py im frischen venv"
"$VENV/bin/python" sanity_check.py
RC=$?
say "  sanity_check.py: Exit $RC"
if [ "$RC" -ne 0 ]; then
  rollback
  say "ERGEBNIS: RESTORE_FEHLER"
  exit 1
fi

if [ "${ISAAC_RESTORE_KEEP_BACKUP:-0}" = "1" ]; then
  say "Backup behalten: $BACKUP (ISAAC_RESTORE_KEEP_BACKUP=1)"
else
  rm -rf "$BACKUP"
  RC=$?
  say "altes venv entfernt: Exit $RC"
fi

say "Hinweis: ein laufender Preview-Kernel arbeitet weiter aus dem alten venv – neu starten."
say "ERGEBNIS: RESTORE_OK"
exit 0
