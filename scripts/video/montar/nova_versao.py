import json
import re
from pathlib import Path

from scripts.video.montar.base import ErroDeMontagem, dizer

VERSAO = re.compile(r"^v[1-9]\d*$")
SUFIXO = re.compile(r"-v\d+$")


def nome_novo(arq, versao):
    return f"{SUFIXO.sub('', arq.stem)}-{versao}"


def nova_versao(arq, versao):
    if not VERSAO.match(versao or ""):
        raise ErroDeMontagem(f"nova-versao precisa do nome da versao, como v3 (veio {versao!r})")
    destino = arq.with_name(nome_novo(arq, versao) + ".json")
    if destino.exists():
        raise ErroDeMontagem(f"{destino} ja existe: nova-versao nao sobrescreve")
    cfg = json.loads(arq.read_text(encoding="utf-8"))
    saida = Path(cfg["saida"])
    cfg["saida"] = str(saida.with_name(f"{destino.stem}{saida.suffix}"))
    cfg["versao"] = {"nome": versao, "de": arq.stem}
    cfg.setdefault("ajustes", [])
    cfg.setdefault("motions", [])
    destino.write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    dizer(f"nova-versao: {destino} copia {arq.name} (saida {cfg['saida']}); mude so `ajustes` (trecho, inicio, muda), `motions` e `velocidade` dela, e rode `montar {destino.name} regras`")
    return 0
