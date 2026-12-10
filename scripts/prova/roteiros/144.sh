#!/bin/bash
set -euo pipefail
script=scripts/vps-setup.sh
minimo=/usr/local/bin:/usr/bin:/bin
versao=$(sed -n 's/^RUFF_VERSION="\${RUFF_VERSION:-\([0-9.]*\)}"$/\1/p' "$script")
trecho=$(grep -E '^(uv tool install "ruff==|\[ "\$\(readlink /usr/local/bin/ruff|env -i PATH=/usr/local/bin:/usr/bin:/bin ruff --version)' "$script")
[ -n "$versao" ] && [ "$(printf '%s\n' "$trecho" | wc -l)" = 3 ] || { echo "o passo do ruff do $script mudou de forma"; exit 1; }
echo "passo do ruff do $script (versão fixa $versao):"
printf '%s\n' "$trecho"
alvo=$(readlink /usr/local/bin/ruff || true)
restaurar() { [ -e /usr/local/bin/ruff ] || [ -z "$alvo" ] || sudo -n ln -sf "$alvo" /usr/local/bin/ruff; }
trap restaurar EXIT
sudo -n rm -f /usr/local/bin/ruff
if env -i PATH=$minimo bash -c 'command -v ruff'; then echo "sem o link, um shell com PATH=$minimo ainda acha um ruff"; exit 1; fi
echo "1. sem o link, um shell com PATH=$minimo não acha o ruff"
erros=$(mktemp)
rodar() { RUFF_VERSION=$versao bash -euo pipefail -c "$trecho" 2>"$erros" || { tail -n 5 "$erros"; echo "o passo do ruff saiu com erro"; return 1; }; }
saida=$(rodar) || { echo "$saida"; exit 1; }
[ "$saida" = "ruff $versao" ] || { echo "a primeira rodada do passo disse \"$saida\", não \"ruff $versao\""; exit 1; }
[ "$(readlink /usr/local/bin/ruff)" = "$HOME/.local/bin/ruff" ] || { echo "o link não aponta para $HOME/.local/bin/ruff"; exit 1; }
echo "2. a primeira rodada do passo saiu com 0, disse \"$saida\" e criou /usr/local/bin/ruff -> $HOME/.local/bin/ruff"
antes=$(stat -c '%i %Y' /usr/local/bin/ruff)
saida=$(rodar) || { echo "$saida"; exit 1; }
[ "$saida" = "ruff $versao" ] && [ "$(stat -c '%i %Y' /usr/local/bin/ruff)" = "$antes" ] || { echo "a segunda rodada mudou o link ou disse \"$saida\""; exit 1; }
echo "3. a segunda rodada saiu com 0, disse \"$saida\" e não recriou o link (mesmo inode e mtime)"
achado=$(env -i PATH=$minimo bash -c 'command -v ruff')
[ "$achado" = /usr/local/bin/ruff ] || { echo "um shell com PATH=$minimo acha \"$achado\""; exit 1; }
env -i HOME="$HOME" PATH=$minimo python3 scripts/freios/freios.py --tudo --so externos > "${TMPDIR:-/tmp}/lote-144-freios.txt" 2>&1 || { tail -n 5 "${TMPDIR:-/tmp}/lote-144-freios.txt"; echo "freios --so externos falhou com PATH=$minimo"; exit 1; }
echo "4. com PATH=$minimo (sem ~/.local/bin): command -v ruff acha $achado, e freios.py --tudo --so externos passa: $(tail -n 1 "${TMPDIR:-/tmp}/lote-144-freios.txt")"
grep -q '/usr/local/bin' docs/vps-paridade.md && grep -q 'ruff' docs/vps-paridade.md || { echo "docs/vps-paridade.md não diz o link do ruff"; exit 1; }
echo "5. docs/vps-paridade.md diz o link do ruff em /usr/local/bin"
