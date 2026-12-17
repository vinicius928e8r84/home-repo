#!/bin/bash
set -euo pipefail
raiz=$PWD
base=${LOTE_BASE:-origin/main}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/lote-${LOTE_PR:-x}-XXXX")
arvore="$tmp/pr187"
trap 'git -C "$raiz" worktree remove --force "$arvore" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
falha() { echo "$1"; exit 1; }

python3 - "$base" <<'PY' || falha "o excecoes.json do lote não é o da base com os três nomes novos ao lado dos velhos"
import json, subprocess, sys
base = json.loads(subprocess.run(["git", "show", sys.argv[1] + ":scripts/freios/excecoes.json"], capture_output=True, text=True, check=True).stdout)
lote = json.load(open("scripts/freios/excecoes.json", encoding="utf-8"))
novos = {"scripts/crew.py": "scripts/time_cli.py", "scripts/crew_firstmate.py": "scripts/time_firstmate.py", "scripts/crew_vigia.py": "scripts/time_vigia.py"}
esperado = {}
for categoria, itens in base.items():
    esperado[categoria] = []
    for item in itens:
        esperado[categoria].append(item)
        if item["glob"] in novos:
            esperado[categoria].append(dict(glob=novos[item["glob"]], motivo=item["motivo"].replace("o crew.py carrega", "o time_cli.py carrega")))
assert lote == esperado, "difere"
acrescimos = sum(len(v) for v in lote.values()) - sum(len(v) for v in base.values())
print("1. excecoes.json = o da base + %d entradas, cada nome novo logo depois do velho, com o mesmo motivo; nada saiu" % acrescimos)
PY
diff <(git show "$base:scripts/freios/ruff.toml") scripts/freios/ruff.toml | grep -E '^[<>]' > "$tmp/ruff.diff" || true
[ "$(cat "$tmp/ruff.diff")" = '>   "scripts/time_cli.py",' ] || falha "o ruff.toml do lote difere da base em mais que o time_cli.py: $(cat "$tmp/ruff.diff")"
echo "2. ruff.toml = o da base + \"scripts/time_cli.py\" no extend-exclude"
python3 -m unittest scripts.freios.test_excecoes > "$tmp/testes.txt" 2>&1 || { tail -n 20 "$tmp/testes.txt"; falha "os testes das exceções falharam"; }
echo "3. testes das exceções no lote: $(grep -E '^Ran ' "$tmp/testes.txt"), $(tail -n 1 "$tmp/testes.txt")"

git fetch -q origin refs/pull/187/head
cabeca=$(git rev-parse FETCH_HEAD)
git worktree add --detach -q "$arvore" "$cabeca"
[ -f "$arvore/scripts/time_cli.py" ] || falha "o head $cabeca da #187 não tem o scripts/time_cli.py"
[ -d "$raiz/scripts/freios/node_modules" ] && ln -s "$raiz/scripts/freios/node_modules" "$tmp/node_modules"

freios_de() {
  rm -rf "$arvore/scripts/freios"
  git -C "$raiz" archive "$1" scripts/freios | tar -x -C "$arvore"
  [ -e "$tmp/node_modules" ] && ln -s "$tmp/node_modules" "$arvore/scripts/freios/node_modules"
  (cd "$arvore" && python3 scripts/freios/freios.py --tudo --sem-testes > "$tmp/freios-$2.txt" 2>&1)
}

set +e; freios_de "$base" base; saida_base=$?; set -e
[ "$saida_base" -ne 0 ] || falha "com os freios da base, a #187 já passa: não há o que esta PR conserte"
reprovados=$(grep -E '^✗' "$tmp/freios-base.txt" | sed -E 's/^✗ ([a-z_]+).*/\1/' | tr '\n' ' ')
echo "4. #187 no head ${cabeca:0:12} com os freios da base ${base:0:12} (o que o CI faz hoje): saída $saida_base, reprovados: $reprovados"

lote=$(git -C "$raiz" rev-parse HEAD)
set +e; freios_de "$lote" lote; saida_lote=$?; set -e
[ "$saida_lote" -eq 0 ] || { grep -E '^✗' -A4 "$tmp/freios-lote.txt" | head -n 30; falha "com os freios do lote, a #187 ainda reprova"; }
echo "5. #187 no mesmo head com os freios do lote ${lote:0:12}: saída 0, $(tail -n 1 "$tmp/freios-lote.txt"); $(grep -c -E '^✓' "$tmp/freios-lote.txt") verificações passaram$(grep -q -i 'eslint.*pul' "$tmp/freios-lote.txt" && echo ', ESLint pulado: sem node_modules no lote')"
echo "prova da #${LOTE_PR:-?} passou"
