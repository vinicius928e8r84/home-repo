#!/usr/bin/env bash
set -euo pipefail
herdr="$HOME/.local/share/crew/bin/herdr"
vivo() { "$herdr" --session time status server 2>/dev/null | grep -q 'status: running'; }
if [ "${1:-}" = conferir ]; then vivo; exit; fi
IFS= read -r CLAUDE_CODE_OAUTH_TOKEN
export CLAUDE_CODE_OAUTH_TOKEN HERDR_SESSION=time
if ! vivo; then
  setsid nohup timeout -k 10 "$1" bash -c 'while true; do "$0" --session time server; sleep 3; done' "$herdr" >"$HOME/herdr.log" 2>&1 </dev/null &
fi
for _ in $(seq 1 30); do vivo && exit 0; sleep 1; done
exit 1
