from difflib import SequenceMatcher
from typing import NamedTuple

from scripts.video import roteiro
from scripts.video.fala import normalizar
from scripts.video.limiares import LIMIARES

ACHADO_MINIMO = LIMIARES["alinhamento"]["achado_minimo"]
PALAVRAS_MINIMAS = LIMIARES["alinhamento"]["palavras_minimas"]


class Casada(NamedTuple):
    palavras: list
    posicoes: list
    achado: float


def blocos_do_alinhamento(formas_frase, formas_ditas):
    n, m = len(formas_frase), len(formas_ditas)
    achados = SequenceMatcher(None, formas_frase[::-1], formas_ditas[::-1], autojunk=False).get_matching_blocks()
    return sorted(
        ((n - a - tamanho, m - b - tamanho, tamanho) for a, b, tamanho in achados if tamanho), key=lambda bloco: bloco[1]
    )


def cadeia_da_semente(blocos, n):
    semente = max(blocos, key=lambda bloco: (bloco[2], bloco[1]))
    return [b for b in blocos if semente[1] - n <= b[1] <= semente[1] + n]


def posicoes_na_janela(formas_frase, formas_janela):
    trechos = roteiro.trecho_dito_de_cada_palavra(formas_frase, formas_janela)
    return [t[0] if t and t[1] - t[0] == 1 else None for t in trechos]


def casar(formas_frase, palavras_ditas):
    formas_ditas = [normalizar(p["palavra"]) for p in palavras_ditas]
    blocos = blocos_do_alinhamento(formas_frase, formas_ditas)
    if not blocos:
        return None
    cadeia = cadeia_da_semente(blocos, len(formas_frase))
    achado = sum(b[2] for b in cadeia) / len(formas_frase)
    if achado < ACHADO_MINIMO or sum(b[2] for b in cadeia) < min(PALAVRAS_MINIMAS, len(formas_frase)):
        return None
    inicio = min(b[1] for b in cadeia)
    fim = max(b[1] + b[2] for b in cadeia)
    return Casada(palavras_ditas[inicio:fim], posicoes_na_janela(formas_frase, formas_ditas[inicio:fim]), round(achado, 2))
