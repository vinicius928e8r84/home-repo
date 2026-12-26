unset CLAUDE_CODE_OAUTH_TOKEN
export CREW_PESADO_MAX=4
if [ -n "${CREW_AGENT_NAME:-}" ] && mkdir -p "/tmp/de/$CREW_AGENT_NAME" 2>/dev/null; then
  export TMPDIR="/tmp/de/$CREW_AGENT_NAME"
  pkill() { "$HOME/.local/so-meu/pkill" "$@"; }
  killall() { "$HOME/.local/so-meu/killall" "$@"; }
  export -f pkill killall
fi
