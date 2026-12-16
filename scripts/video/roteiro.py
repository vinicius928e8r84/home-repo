import re
from difflib import SequenceMatcher

from scripts.video.fala import normalizar

VOGAIS = set("aeiouy")
ENDINGS = ("ing", "ed", "es", "s", "d")
RADICAL_MINIMO = 3
CATEGORIAS = ("consoante_final", "vogal", "terminacao", "outra")


def formas_do_texto(texto):
    return [f for f in (normalizar(t) for t in re.findall(r"[\w'’-]+", texto)) if f]


def formas_das_palavras(palavras):
    return [f for f in (normalizar(p["palavra"]) for p in palavras) if f]


def radicais(palavra):
    achados = {palavra}
    for fim in ENDINGS:
        if palavra.endswith(fim):
            achados.add(palavra[: -len(fim)])
    return {r for r in achados if len(r) >= RADICAL_MINIMO}


def categoria_da_troca(roteiro, dito):
    if radicais(roteiro) & radicais(dito):
        return "terminacao"
    comum = 0
    while comum < min(len(roteiro), len(dito)) and roteiro[comum] == dito[comum]:
        comum += 1
    restos = roteiro[comum:] + dito[comum:]
    if comum and not VOGAIS & set(restos):
        return "consoante_final"
    if roteiro[0] == dito[0] and roteiro[-1] == dito[-1]:
        return "vogal"
    return "outra"


def alinhar(formas_do_roteiro, formas_ditas):
    return SequenceMatcher(None, formas_do_roteiro, formas_ditas, autojunk=False).get_opcodes()


def trocas(formas_do_roteiro, formas_ditas):
    pares = [
        (formas_do_roteiro[i1], formas_ditas[j1])
        for tag, i1, i2, j1, j2 in alinhar(formas_do_roteiro, formas_ditas)
        if tag == "replace" and i2 - i1 == 1 and j2 - j1 == 1
    ]
    achadas = {categoria: [] for categoria in CATEGORIAS}
    for roteiro, dito in pares:
        achadas[categoria_da_troca(roteiro, dito)].append({"roteiro": roteiro, "dito": dito})
    return {"por_mil": round(1000 * len(pares) / len(formas_ditas), 1), "n": len(pares), **achadas}


def trecho_dito_de_cada_palavra(formas_do_roteiro, formas_ditas):
    trechos = [None] * len(formas_do_roteiro)
    for tag, i1, i2, j1, j2 in alinhar(formas_do_roteiro, formas_ditas):
        if tag in ("equal", "replace"):
            for i in range(i1, i2):
                trechos[i] = (j1 + (i - i1), j1 + (i - i1) + 1) if tag == "equal" else (j1, j2)
    return trechos


def posicoes_do_termo(formas_do_roteiro, termo):
    tamanho = len(termo)
    return [i for i in range(len(formas_do_roteiro) - tamanho + 1) if formas_do_roteiro[i:i + tamanho] == termo]


def dito_do_termo(formas_ditas, trechos, inicio, tamanho):
    achados = [t for t in trechos[inicio:inicio + tamanho] if t]
    if not achados:
        return None
    return " ".join(formas_ditas[min(t[0] for t in achados):max(t[1] for t in achados)])


def termos(formas_do_roteiro, formas_ditas, lista):
    trechos = trecho_dito_de_cada_palavra(formas_do_roteiro, formas_ditas)
    achados = {}
    for texto in lista:
        termo = formas_do_texto(texto)
        posicoes = posicoes_do_termo(formas_do_roteiro, termo) if termo else []
        if not posicoes:
            raise ValueError(f"o termo {texto!r} não aparece no roteiro")
        ditos = (dito_do_termo(formas_ditas, trechos, i, len(termo)) for i in posicoes)
        achados[" ".join(termo)] = next((d for d in ditos if d), None)
    return achados
