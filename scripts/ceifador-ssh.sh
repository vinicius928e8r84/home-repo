#!/bin/sh
USUARIO="${CEIFADOR_USUARIO:-$(id -un)}"
PROC="${CEIFADOR_PROC:-/proc}"
ESTADO="${CEIFADOR_ESTADO:-$HOME/.cache/ceifador-ssh/estado}"
PARADO="${CEIFADOR_PARADO:-1800}"
AGORA="${CEIFADOR_AGORA:-$(date +%s)}"
MATAR="${CEIFADOR_MATAR:-kill}"

mkdir -p "$(dirname "$ESTADO")"
touch "$ESTADO"
novo="$ESTADO.novo"
: > "$novo"

depois_do_nome() { sed 's/^.*) //' "$1" 2>/dev/null; }

pais="$(for stat in "$PROC"/[0-9]*/stat; do depois_do_nome "$stat" | awk '{print $2}'; done)"

for dir in "$PROC"/[0-9]*; do
  pid="${dir##*/}"
  nome="$({ tr -d '\0' < "$dir/cmdline"; } 2>/dev/null)"
  case "$nome" in "sshd: $USUARIO@notty"*) ;; *) continue ;; esac
  if printf '%s\n' "$pais" | grep -qx "$pid"; then continue; fi
  inicio="$(depois_do_nome "$dir/stat" | awk '{print $20}')"
  trocas="$(awk '/ctxt_switches/ { soma += $2 } END { print soma + 0 }' "$dir/status" 2>/dev/null)"
  desde="$AGORA"
  anterior="$(grep "^$pid $inicio $trocas " "$ESTADO" | tail -n 1)"
  if [ -n "$anterior" ]; then desde="${anterior##* }"; fi
  if [ $((AGORA - desde)) -ge "$PARADO" ]; then
    echo "$(date -d "@$AGORA" '+%F %T' 2>/dev/null || echo "$AGORA") matou $pid: sshd sem filho e sem atividade ha $((AGORA - desde))s"
    $MATAR "$pid"
  else
    echo "$pid $inicio $trocas $desde" >> "$novo"
  fi
done

mv -f "$novo" "$ESTADO"
