#!/bin/bash
set -euo pipefail
testes="${TMPDIR:-/tmp}/lote-$LOTE_PR-testes.txt"
python3 -m unittest scripts.test_prova_em_lote > "$testes" 2>&1 || { tail -n 20 "$testes"; echo "os testes da ferramenta falharam"; exit 1; }
echo "1. testes da ferramenta na árvore do lote: $(grep -E '^Ran ' "$testes"), $(tail -n 1 "$testes")"
branch=$(git rev-parse --abbrev-ref HEAD)
assunto=$(git log -1 --format=%s)
case "$branch" in lote/prova-*) ;; *) echo "a árvore não está num branch de lote: $branch"; exit 1 ;; esac
[ "$assunto" = "lote: #$LOTE_PR no head $LOTE_HEAD" ] || { echo "o último commit do lote é \"$assunto\""; exit 1; }
[ "$(git rev-parse HEAD^1)" = "$LOTE_BASE" ] && [ "$(git rev-parse HEAD^2)" = "$LOTE_HEAD" ] || { echo "o merge do lote não é base + head exato"; exit 1; }
echo "2. a árvore é o branch $branch: merge de origin/main $LOTE_BASE com o head exato $LOTE_HEAD"
git diff --quiet "$LOTE_HEAD" HEAD -- scripts/prova_em_lote.py scripts/test_prova_em_lote.py || { echo "a ferramenta no lote difere do head"; exit 1; }
echo "3. scripts/prova_em_lote.py e o teste dela no lote são os do head"
