from typing import NamedTuple

from scripts.video import roteiro
from scripts.video.ensaio import config

MARGEM_S = config.LIMIARES["corte"]["margem_s"]


class Fonte(NamedTuple):
    rotulos: list
    cortes: list


def firme(cortes, indice, passo):
    while 0 < indice < len(cortes) - 1 and not cortes[indice]["ok"]:
        indice += passo
    return indice


def inicio_da_fatia(corte):
    return round(max(corte["t"], corte["ate"] - MARGEM_S), 3) if corte["silencio"] else corte["t"]


def fim_da_fatia(corte):
    return round(min(corte["t"], corte["de"] + MARGEM_S), 3) if corte["silencio"] else corte["t"]


def fatia(fonte, de, ate):
    a, b = firme(fonte.cortes, de, -1), firme(fonte.cortes, ate, 1)
    texto = " ".join(fonte.rotulos[a:b])
    inicio, fim = inicio_da_fatia(fonte.cortes[a]), fim_da_fatia(fonte.cortes[b])
    return {"t": texto, "a": inicio, "b": fim, "ligada": (a, b) != (de, ate)}


def blocos_da_frase(formas, blocos, onde):
    faixas, inicio = [], 0
    for texto in blocos:
        tamanho = len(roteiro.formas_do_texto(texto))
        faixas.append((inicio, inicio + tamanho))
        inicio += tamanho
    if not blocos or inicio != len(formas) or any(a == b for a, b in faixas):
        return [], [f"{onde}: os blocos do mapa não cobrem a frase inteira"]
    return faixas, []


def fortes_da_frase(formas, termos, onde):
    faixas, falhas = [], []
    for termo in termos:
        formas_do_termo = roteiro.formas_do_texto(termo)
        posicoes = roteiro.posicoes_do_termo(formas, formas_do_termo) if formas_do_termo else []
        if not posicoes:
            falhas.append(f"{onde}: a palavra forte {termo!r} não aparece na frase")
        faixas += [(p, p + len(formas_do_termo)) for p in posicoes[:1]]
    if not termos:
        falhas.append(f"{onde}: a frase não tem palavra forte no mapa")
    return sorted(faixas), falhas


def tres_palavras(n):
    if n <= 3:
        return [(0, n)]
    return [(i, i + 3) for i in range(n - 2)]


def fatias_das_faixas(fonte, deslocamento, faixas):
    return [fatia(fonte, deslocamento + de, deslocamento + ate) for de, ate in faixas]


def sem_repetidas(lista):
    vistas, saida = set(), []
    for item in lista:
        if (item["a"], item["b"]) not in vistas:
            vistas.add((item["a"], item["b"]))
            saida.append(item)
    return saida


def da_frase(entrada, fonte, deslocamento, onde):
    texto, mapa = entrada
    formas = roteiro.formas_do_texto(texto)
    n = len(formas)
    faixas_blocos, falhas = blocos_da_frase(formas, mapa.get("blocos") or [], onde)
    faixas_fortes, mais = fortes_da_frase(formas, mapa.get("forte") or [], onde)
    resultado = {
        "texto": texto, "mapa": {c: mapa.get(c) for c in ("forte", "blocos", "entonacao", "intencao")},
        "palavras": fatias_das_faixas(fonte, deslocamento, [(i, i + 1) for i in range(n)]),
        "tres": sem_repetidas(fatias_das_faixas(fonte, deslocamento, tres_palavras(n))),
        "blocos": fatias_das_faixas(fonte, deslocamento, faixas_blocos),
        "frase": fatias_das_faixas(fonte, deslocamento, [(0, n)])[0],
        "fortes": fatias_das_faixas(fonte, deslocamento, faixas_fortes),
    }
    return resultado, falhas + mais
