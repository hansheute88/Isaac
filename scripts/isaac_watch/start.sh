#!/bin/sh
set -eu
# Keep the observer isolated from the kernel's provider credentials.
setpriv --reuid=nobody --regid=nogroup --clear-groups --no-new-privs env -i PATH=/usr/local/bin:/usr/bin:/bin PORT="${PORT:-7860}" ISAAC_WATCH_INTERVAL_S="${ISAAC_WATCH_INTERVAL_S:-3600}" python /app/scripts/isaac_watch/observe.py &
exec python isaac_core.py
