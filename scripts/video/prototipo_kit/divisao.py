from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scripts.video.prototipo_kit import marcas

AQUI = Path(__file__).resolve().parent
MAXIMO = 14
CONJUNCOES = {"and", "but", "so", "or", "then", "because", "'cause", "that", "which", "if", "when", "while", "where", "until"}
CUSTO_LIGADA = 3
CUSTO_COMUM = 2
CUSTO_CONJUNCAO = 1


def custo_do_corte(anterior: list[dict], seguinte: list[dict], texto: str) -> int:
    primeira = next((i for i in seguinte if "t" in i), {})
    if "elo" in primeira or texto.startswith("_"):
        return CUSTO_LIGADA
    if any("pausa" in i for i in anterior[-2:]):
        return 0
    return CUSTO_CONJUNCAO if primeira.get("t", "").lower() in CONJUNCOES else CUSTO_COMUM


def cortes(linhas: list[str], maximo: int = MAXIMO) -> list[int]:
    itens = [marcas.linha(t) for t in linhas]
    n = [len(marcas.palavras(i)) for i in itens]
    if sum(n) <= maximo:
        return []
    melhor: dict[int, tuple[tuple[int, int], list[int]]] = {0: ((0, 0), [])}
    for fim in range(1, len(linhas) + 1):
        for inicio in range(fim):
            if inicio not in melhor or sum(n[inicio:fim]) > maximo:
                continue
            (partes, custo), lista = melhor[inicio]
            extra = custo_do_corte(itens[inicio - 1], itens[inicio], linhas[inicio]) if inicio else 0
            candidato = ((partes + 1, custo + extra), lista + ([inicio] if inicio else []))
            if fim not in melhor or candidato[0] < melhor[fim][0]:
                melhor[fim] = candidato
    return melhor[len(linhas)][1]


def partes(linhas: list[str], maximo: int = MAXIMO) -> list[list[str]]:
    limites = [0, *cortes(linhas, maximo), len(linhas)]
    return [linhas[a:b] for a, b in zip(limites, limites[1:])]


def listar(pasta: Path = AQUI, cenas=(9, 10, 11, 12)) -> list[dict]:
    saida = []
    for cena in cenas:
        kit = json.loads((pasta / f"cena_{cena}.json").read_text("utf-8"))
        for ponto in kit["pontos"]:
            for frase in ponto["frases"]:
                divididas = partes(frase["linhas"])
                if len(divididas) > 1:
                    saida.append({"id": frase["id"], "partes": [marcas.simples(p) for p in divididas]})
    return saida


def main(argv: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description="frases do kit com mais de 14 palavras e onde cada uma é cortada")
    leitor.add_argument("--pasta", type=Path, default=AQUI)
    leitor.add_argument("--cenas", type=int, nargs="+", default=[9, 10, 11, 12])
    opcoes = leitor.parse_args(argv)
    for item in listar(opcoes.pasta, opcoes.cenas):
        sys.stdout.write(f"{item['id']}\n" + "".join(f"  {len(p.split()):2d} | {p}\n" for p in item["partes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
