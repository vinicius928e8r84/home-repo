import re

from scripts.video import transcricao
from scripts.video.fala import normalizar
from scripts.video.montar.frases import frases_do_roteiro

COLADAS_S = 0.3


def formas_do_vocabulario(P):
    textos = [transcricao.VOCABULARIO]
    try:
        textos += [fr for _, _, fr in frases_do_roteiro(P)]
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return {f for t in textos for f in (normalizar(w) for w in re.findall(r"[\w'’-]+", t)) if f}


def letras(forma):
    return "".join(sorted(forma))


def com_vocabulario(ditas, formas):
    por_letras = {letras(f): f for f in sorted(formas)}
    saida = []
    for d in ditas:
        forma = normalizar(d["palavra"])
        if saida and normalizar(saida[-1]["palavra"]) + forma in formas and d["inicio"] - saida[-1]["fim"] < COLADAS_S:
            saida[-1] = {**saida[-1], "fim": d["fim"], "palavra": normalizar(saida[-1]["palavra"]) + forma}
            continue
        igual = por_letras.get(letras(forma))
        saida.append({**d, "palavra": igual} if forma and forma not in formas and igual else d)
    return saida
