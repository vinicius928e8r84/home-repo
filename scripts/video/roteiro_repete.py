import re
from itertools import combinations

from scripts.video import roteiro_dados
from scripts.video.fala import FUNCIONAIS
from scripts.video.roteiro import formas_do_texto
from scripts.video.roteiro_termos import Achado, caule

CONTEUDO_NAO = FUNCIONAIS | set("one two will would can could should just very really then than also when what which who how your our their his her they them these those if about into out up down over".split())


def trios_do_texto(frases):
    palavras = [caule(f) for f in formas_do_texto(" ".join(frases)) if f not in CONTEUDO_NAO]
    return {tuple(palavras[i:i + 3]) for i in range(len(palavras) - 2)}


def pontos_de_conteudo(cenas):
    return [(cena.numero, ponto.onde, trios_do_texto(ponto.frases)) for cena in cenas if not cena.fecho for ponto in cena.pontos]


def repetidos(cenas, dados=None):
    dados = dados or roteiro_dados.DADOS
    minimo, limite = dados["trios_minimos_do_ponto"], dados["repeticao_acima_de"]
    achados = []
    for (cena_a, onde_a, trios_a), (cena_b, onde_b, trios_b) in combinations(pontos_de_conteudo(cenas), 2):
        if cena_a == cena_b or len(trios_a) < minimo or len(trios_b) < minimo:
            continue
        comuns = len(trios_a & trios_b)
        parte = max(comuns / len(trios_a), comuns / len(trios_b))
        if parte > limite:
            achados.append(Achado(onde_b, "roteiro-repetido", f"{onde_a} (cena {cena_a}) e {onde_b} (cena {cena_b}) dividem {100 * parte:.0f}% dos trios de palavras, acima de {100 * limite:.0f}%"))
    return achados


def padrao_das_partes(dados=None):
    dados = dados or roteiro_dados.DADOS
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(p) for p in dados["partes"]) + r")(?![a-z0-9])", re.IGNORECASE)


def falas_em_partes(cenas, dados=None):
    padrao = padrao_das_partes(dados)
    return [
        Achado(ponto.onde, "um-video-so", f"'{achou.group(0)}': o vídeo é um só, a fala não cita partes: {frase}")
        for cena in cenas for ponto in cena.pontos for frase in ponto.frases for achou in padrao.finditer(frase)
    ]
