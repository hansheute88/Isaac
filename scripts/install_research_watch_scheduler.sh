#!/usr/bin/env bash
# Isaac Research Watch – local scheduler (no GitHub required).
#
# Prints or installs a 30-minute schedule for the current checkout.
# Nothing is installed unless --install is passed.
#
# Usage:
#   bash scripts/install_research_watch_scheduler.sh --cron --print
#   bash scripts/install_research_watch_scheduler.sh --cron --install
#   bash scripts/install_research_watch_scheduler.sh --systemd --print
#   bash scripts/install_research_watch_scheduler.sh --systemd --install
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3 || true)"
fi
[ -n "$PY" ] || { echo "python3 not found" >&2; exit 1; }

LOG="$ROOT/data/research_watch.log"
UNIT="isaac-research-watch"
MODE=""
ACTION=""

for arg in "$@"; do
  case "$arg" in
    --cron|--systemd) MODE="$arg" ;;
    --print|--install) ACTION="$arg" ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done
[ -n "$MODE" ] || MODE="--cron"
[ -n "$ACTION" ] || ACTION="--print"

CRON_LINE="*/30 * * * * cd '$ROOT' && '$PY' scripts/research_watch.py --once >> '$LOG' 2>&1"

print_cron() {
  cat <<EOF
# Isaac Research Watch — every 30 minutes (UTC/local per host crontab)
# Log: $LOG
$CRON_LINE
# No cron daemon on this host? Use the runner's own loop instead:
#   cd '$ROOT' && '$PY' scripts/research_watch.py --loop --interval 1800 --out research_digests >> '$LOG' 2>&1 &
EOF
}

loop_fallback() {
  cat >&2 <<EOF
cron: 'crontab' not found — this host has no cron daemon, so nothing was installed.
cron: run the same 30-minute cadence from the runner's own loop instead:
cron:   cd '$ROOT' && '$PY' scripts/research_watch.py --loop --interval 1800 --out research_digests >> '$LOG' 2>&1 &
cron: stop that background process with the PID your shell prints (or 'kill %1').
cron: details: docs/RESEARCH_WATCH.md, section 4 "Pfad ohne GitHub (lokal, cron oder systemd)".
EOF
}

install_cron() {
  if ! command -v crontab >/dev/null 2>&1; then
    loop_fallback
    return 1
  fi
  mkdir -p "$ROOT/data"
  local current
  current="$(crontab -l 2>/dev/null || true)"
  if printf '%s\n' "$current" | grep -Fq "scripts/research_watch.py --once"; then
    echo "cron: Isaac research watch already installed — no duplicate added."
    return 0
  fi
  {
    printf '%s\n' "$current"
    print_cron
  } | crontab -
  echo "cron: installed 30-minute research watch for $ROOT"
  echo "cron: verify with 'crontab -l'"
}

service_unit() {
  cat <<EOF
[Unit]
Description=Isaac Research Watch (single run)
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=$ROOT
ExecStart=$PY scripts/research_watch.py --once
StandardOutput=append:$LOG
StandardError=append:$LOG
EOF
}

timer_unit() {
  cat <<EOF
[Unit]
Description=Isaac Research Watch every 30 minutes

[Timer]
OnCalendar=*:0/30
Persistent=true
RandomizedDelaySec=120

[Install]
WantedBy=timers.target
EOF
}

print_systemd() {
  echo "# ~/.config/systemd/user/$UNIT.service"
  service_unit
  echo
  echo "# ~/.config/systemd/user/$UNIT.timer"
  timer_unit
  echo
  echo "# install:"
  echo "systemctl --user daemon-reload"
  echo "systemctl --user enable --now $UNIT.timer"
  echo "systemctl --user list-timers $UNIT.timer"
}

install_systemd() {
  local dir="$HOME/.config/systemd/user"
  mkdir -p "$dir" "$ROOT/data"
  service_unit > "$dir/$UNIT.service"
  timer_unit > "$dir/$UNIT.timer"
  echo "systemd: wrote $dir/$UNIT.service and $dir/$UNIT.timer"
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload || true
    if systemctl --user enable --now "$UNIT.timer"; then
      echo "systemd: timer enabled"
      systemctl --user list-timers "$UNIT.timer" || true
    else
      echo "systemd: could not enable timer (no user session bus?) — units are installed; run the commands manually." >&2
    fi
  else
    echo "systemd: systemctl not available — units written but not enabled." >&2
  fi
}

case "$MODE:$ACTION" in
  --cron:--print) print_cron ;;
  --cron:--install) install_cron ;;
  --systemd:--print) print_systemd ;;
  --systemd:--install) install_systemd ;;
esac
