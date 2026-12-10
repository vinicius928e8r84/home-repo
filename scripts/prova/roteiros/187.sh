#!/bin/bash
set -euo pipefail
for v in $(compgen -e); do case "$v" in CREW_*|TIME_*|HERDR_*) unset "$v" ;; esac; done
raiz=$PWD
tmp=$(mktemp -d "${TMPDIR:-/tmp}/lote-${LOTE_PR:-187}-XXXX")
velha="$tmp/velha"
trap 'git -C "$raiz" worktree remove --force "$velha" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
falha() { echo "$1"; exit 1; }

testes="$tmp/testes.txt"
python3 -m unittest scripts.test_crew_atalho scripts.test_crew_coracao scripts.test_crew_frota scripts.test_crew_empurrar scripts.test_crew_remote > "$testes" 2>&1 || { tail -n 20 "$testes"; falha "os testes do atalho, do vigia e da frota falharam"; }
echo "1. testes do atalho, do vigia e da frota na árvore do lote: $(grep -E '^Ran ' "$testes"), $(tail -n 1 "$testes")"

export TIME_STATE_DIR="$tmp/estado"
[ "$(python3 -I scripts/crew.py --help | sed 's/crew\.py/time_cli.py/g')" = "$(python3 -I scripts/time_cli.py --help)" ] || falha "a ajuda do atalho difere da do time_cli.py"
for comando in fila status guard "read ninguem"; do
  set +e
  velho=$(python3 -I scripts/crew.py $comando); cv=$?
  novo=$(python3 -I scripts/time_cli.py $comando); cn=$?
  set -e
  [ "$velho" = "$novo" ] && [ "$cv" = "$cn" ] || falha "crew.py $comando deu ($cv) $velho; time_cli.py $comando deu ($cn) $novo"
  echo "2. crew.py $comando = time_cli.py $comando: saída $cv, $(echo $novo | tr -s ' ' | cut -c1-90)"
done
unset TIME_STATE_DIR

git -C "$raiz" worktree add --detach -q "$velha" "${LOTE_BASE:-origin/main}"
[ -f "$velha/scripts/crew_frota.py" ] && [ ! -f "$velha/scripts/time_cli.py" ] || falha "a base ${LOTE_BASE:-origin/main} já tem o nome novo: não há cópia velha para conferir"
echo "3. cópia velha (a do PC e do Mac até o pull): $(git -C "$velha" rev-parse --short HEAD), com scripts/crew_frota.py e sem time_cli.py"

mkdir -p "$tmp/bin" "$tmp/casas"
cat > "$tmp/bin/ssh" <<'SSH'
#!/bin/bash
while [ "$1" = "-o" ]; do shift 2; done
host=$1; shift
export HOME="$CASAS/$host" TIME_STATE_DIR="$CASAS/$host/estado" CREW_STATE_DIR="$CASAS/$host/estado"
echo "$host: $*" >> "$CASAS/ssh.log"
exec bash -c "$*"
SSH
chmod +x "$tmp/bin/ssh"
export CASAS="$tmp/casas" PATH="$tmp/bin:$PATH"

casa() { rm -rf "$CASAS/$1"; mkdir -p "$CASAS/$1"; ln -s "$2" "$CASAS/$1/home-repo"; }

vps_chama_o_mac() {
  python3 - "$1" <<'PY'
import importlib.util, json, os, sys
spec = importlib.util.spec_from_file_location("time_cli", os.path.join(sys.argv[1], "scripts", "time_cli.py"))
crew = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)
try:
    print(json.dumps(crew.module("time_frota").repassar("mac", ["read", "ninguem"]), ensure_ascii=False))
except crew.Fail as e:
    print(json.dumps(dict(step=e.step, error=e.error), ensure_ascii=False))
PY
}

mac_empurra_para_a_vps() {
  CREW_CHIEF_EM=vps TIME_CHIEF_EM=vps TIME_STATE_DIR="$tmp/estado-mac" CREW_STATE_DIR="$tmp/estado-mac" python3 - "$1" "$2" <<'PY'
import importlib.util, json, os, sys
raiz, modulo = sys.argv[1], sys.argv[2]
principal = "time_cli.py" if modulo.startswith("time_") else "crew.py"
spec = importlib.util.spec_from_file_location("do_mac", os.path.join(raiz, "scripts", principal))
crew = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crew)
empurrar = crew.module(modulo)
conteudo = dict(empurrar.pacote({}), maquina="mac")
print(json.dumps(empurrar.enviar(conteudo), ensure_ascii=False))
PY
}

for mac in velha nova; do
  [ "$mac" = velha ] && copia="$velha" || copia="$raiz"
  casa fm-mac "$copia"
  resposta=$(vps_chama_o_mac "$raiz")
  echo "$resposta" | grep -q "\"step\": \"lookup\"" && echo "$resposta" | grep -q "mac: no worker named 'ninguem'" || falha "VPS nova -> Mac $mac: $resposta"
  echo "4. VPS nova -> Mac na cópia $mac pelo FROTA ($(tail -n 1 "$CASAS/ssh.log")): $resposta"
done

for mac in velha nova; do
  casa vps "$raiz"
  if [ "$mac" = velha ]; then resposta=$(mac_empurra_para_a_vps "$velha" crew_empurrar); else resposta=$(mac_empurra_para_a_vps "$raiz" time_empurrar); fi
  echo "$resposta" | grep -q '"ok": true' && echo "$resposta" | grep -q '"cursor": ' || falha "Mac $mac -> VPS nova: $resposta"
  [ -f "$CASAS/vps/estado/_maquinas/mac/ficha.json" ] || falha "Mac $mac -> VPS nova: a VPS não gravou a ficha do Mac"
  echo "5. Mac na cópia $mac -> VPS nova pelo COMANDO_NA_VPS ($(tail -n 1 "$CASAS/ssh.log")): $resposta; a VPS gravou _maquinas/mac/ficha.json"
done
echo "prova da #${LOTE_PR:-187} passou"
