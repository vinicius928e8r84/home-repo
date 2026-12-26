#!/usr/bin/env bash
set -euo pipefail
aqui="$(dirname "$(readlink -f "$0")")"
mkdir -p "$HOME/.local/so-meu" "$HOME/.local/bin"
install -m 755 "$aqui/so_meu.py" "$HOME/.local/so-meu/pkill.novo"
mv "$HOME/.local/so-meu/pkill.novo" "$HOME/.local/so-meu/pkill"
for nome in "$HOME/.local/so-meu/killall" "$HOME/.local/bin/pkill" "$HOME/.local/bin/killall"; do ln -sfn "$HOME/.local/so-meu/pkill" "$nome"; done
cp "$aqui/ambiente.sh" "$HOME/.sem-segredo.novo"
mv "$HOME/.sem-segredo.novo" "$HOME/.sem-segredo"
