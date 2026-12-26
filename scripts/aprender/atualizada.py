import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import guarda

PASTA = Path.home() / "video-dados/persona"
ARQUIVO = "voz/atualizada.json"
NOMES = {
    "post": "notas em posts",
    "roteiro": "respostas de roteiro",
    "ditado": "ditados",
    "wispr": "ditados do Wispr",
    "barra": "notas nas páginas",
    "fala": "falas",
    "escolha": "decisões em páginas",
    "zap": "mensagens de WhatsApp",
    "postou": "posts publicados",
}


def _ler(pasta):
    caminho = pasta / ARQUIVO
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}


def _gravar(pasta, estado):
    guarda.trocar(pasta / ARQUIVO, json.dumps(estado, ensure_ascii=False, indent=1) + "\n")


def hora_do_dono(pasta, agora):
    arquivo = pasta / "fuso.txt"
    fuso = ZoneInfo(arquivo.read_text(encoding="utf-8").strip()) if arquivo.exists() else None
    return agora.astimezone(fuso).isoformat(timespec="minutes")


def dia_do_dono(pasta, agora):
    return datetime.fromisoformat(hora_do_dono(pasta, agora)).date()


def comecar(pasta, quando):
    _gravar(pasta, _ler(pasta) | {"tentativa": quando})


def mudancas(antes, depois):
    return len({json.dumps(r, sort_keys=True) for r in depois} - {json.dumps(r, sort_keys=True) for r in antes})


def terminar(pasta, quando, lidas, regras_mudadas):
    fontes = Counter(unidade["origem"] for unidade in lidas)
    _gravar(pasta, {"boa": {"quando": quando, "fontes": fontes, "regras_mudadas": regras_mudadas}})


def _dia(quando):
    return f"{datetime.fromisoformat(quando):%d/%m às %H:%M}"


def _de_hoje(boa, parada):
    mudadas = boa["regras_mudadas"]
    contadas = "1 regra mudou" if mudadas == 1 else f"{mudadas} regras mudaram"
    fontes = ", ".join(f"{n} {NOMES.get(origem, origem)}" for origem, n in boa["fontes"].items()) or "nenhum trecho novo"
    depois = f"; uma tentativa depois, em {_dia(parada)}, ficou incompleta" if parada else ""
    return f"Voz atualizada hoje, {_dia(boa['quando'])}: {contadas}; fontes: {fontes}{depois}."


def conferir(pasta=PASTA, agora=None):
    estado = _ler(pasta)
    boa, parada = estado.get("boa"), estado.get("tentativa")
    if boa and boa["quando"][:10] == hora_do_dono(pasta, agora or datetime.now(UTC))[:10]:
        return True, _de_hoje(boa, parada)
    ultima = f"última atualização boa em {_dia(boa['quando'])}" if boa else "nunca houve uma atualização boa"
    if parada:
        return False, f"Voz desatualizada: a rodada de {_dia(parada)} ficou incompleta; {ultima}."
    if boa:
        return False, f"Voz desatualizada: {ultima}."
    return False, "Voz nunca atualizada: a rotina ainda não rodou."


def main(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.aprender.atualizada")
    analisador.add_argument("--pasta", type=Path, default=PASTA)
    certo, frase = conferir(analisador.parse_args(lista).pasta)
    print(frase)
    return 0 if certo else 1


if __name__ == "__main__":
    sys.exit(main())
