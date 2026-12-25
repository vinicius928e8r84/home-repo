#!/usr/bin/env bash
set -euo pipefail
export USER=factory GH_OWNER=vinicius928e8r84
GH=https://github.com/vinicius928e8r84
cd "$HOME"
[ "$(id -un)" = factory ] && [ -f /etc/ssh/sshd_config.d/00-pod.conf ] || { echo "FALHOU: isto só roda dentro do pod" >&2; exit 1; }
for repo in home-repo PerpetualMiner; do
  [ -d "$repo/.git" ] || git clone --quiet "$GH/$repo" "$repo"
done
receita="$HOME/home-repo/scripts/vps-setup.sh"
tailscale() { :; }
secao() {
  local texto
  texto="$(TITULO="step \"$1" awk 'index($0, "step \"") == 1 { dentro = index($0, ENVIRON["TITULO"]) == 1 } dentro' "$receita")"
  [ -n "$texto" ] || { echo "FALHOU: o vps-setup.sh não tem mais a parte: $1" >&2; exit 1; }
  eval "$texto"
}
eval "$(sed -n '1,/^step() /p' "$receita")"
secao "base packages"
secao "Node "
secao "uv "
secao "directories"
secao "herdr \$HERDR_VERSION in"
secao "herdr does not restore"
secao "pi \$PI_VERSION"
secao "herdr integration for pi"
secao "pi-claude-bridge"
secao "compaction override"
secao "Chromium "

step "o que o container não tem"
sudo tee /usr/local/bin/systemd-run >/dev/null <<'EOF'
#!/usr/bin/env bash
while [ $# -gt 0 ] && [ "$1" != -- ]; do shift; done
shift
metade="$(python3 -c 'import os; c = sorted(os.sched_getaffinity(1)); print(",".join(map(str, c[:max(1, len(c) // 2)])))')"
exec nice -n 10 taskset -c "$metade" "$@"
EOF
sudo chmod 755 /usr/local/bin/systemd-run
printf 'unset CLAUDE_CODE_OAUTH_TOKEN\nexport CREW_PESADO_MAX=${CREW_PESADO_MAX:-3}\n' > "$HOME/.sem-segredo"
sed -i "2i export BASH_ENV=\"$HOME/.sem-segredo\"" "$PI"
sudo ln -sf "$HOME/.local/bin/claude" /usr/local/bin/claude
git config --global user.name "vinicius928e8r84"
git config --global user.email "vinicius928e8r84@users.noreply.github.com"
for repo in home-repo PerpetualMiner; do git -C "$repo" remote set-url --push origin "o-pod-nao-envia"; done

touch "$HOME/.pod-pronto"
echo "POD PRONTO"
